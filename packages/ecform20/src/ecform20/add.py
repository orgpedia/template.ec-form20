"""``ecform20 add <folder>`` (``make add FROM=import/fetch/<name>``): the second of the two steps for new data (the
template's spec §E16a). The files a fetch left (its manifest.csv, imp/fetching.py) taken into the state, read and checked:

  1. each new file under its record key in import/ (cloned: no disk used), with its infos; nothing already there is
     changed: the same address or the same bytes is the same source, and a constituency's second file is <unit>-2
  2. its PDFs measured; the text PDFs read (docflow, free), the scans taken as far as it goes without paying
  3. the scans' strips counted and priced. ``PAY=1`` sends them to IndicOCR, waits, and goes on (MAX_COST=8 dollars at most)
  4. the GovDoc files exported, the votes as CSV files for these elections, the three checks

What became of each file is in <folder>/added.tsv. Run it again after a stop, or with PAY=1: what is done is passed over.
Only this state is touched, and nothing is committed or sent, but for the OCR with PAY=1.
"""

from __future__ import annotations

import argparse
import csv
import json
import os
import re
import shlex
import subprocess
import sys
from collections import Counter
from pathlib import Path

from ecform20.dataset import GOVDOC
from ecform20.imp import fetching
from ecform20.imp.lib.hashes import sha1_b32_file
from ecform20.imp.lib.infos import InfoStore, now_utc
from ecform20.imp.lib.manifests import COLUMNS as KEPT_BY_HAND
from ecform20.imp.lib.paths import Paths
from ecform20.imp.take_downloads import place, sniff, utc
from ecform20.state import ELECTION_RE, election_of, kind_of, listed, load_state, unit

ADDED = ("record_key", "what", "status", "check", "why", "path", "url")


def say(text: str) -> None:
  print(text, flush=True)


# --------------------------------------------------------------------------------------------- 1. the files taken in
class Taken:
  """The state's sources of one form (form20 or pslists), to which the fetched files are added."""

  def __init__(self, st, form: str):
    self.st, self.form, self.last = st, form, "form20" if form == "form20" else "pslist"
    self.store = InfoStore(Paths(st.root, st.code, st.dataset.split("/")[-1], form)).load(kinds=("urlinfos", "downloadinfos"))
    self.by_url = {(r.get("source_url"), election_of(k)): k for k in self.store.keys()
                   if (r := self.store.get("urlinfos", k) or {}).get("source_url")}
    self.new_keys: list[str] = []
    self.rows: dict[str, list[dict]] = {}

  def file_of(self, key: str) -> Path | None:
    ext = self.store.row("downloadinfos", key).get("format") or "pdf"
    p = self.st.pdf(key, ext)
    return p if p.exists() else None

  def same(self, key: str, src: Path, sha: str) -> bool:
    """Is the source under this key this file? By its bytes, or its recorded hash when the file is not here."""
    p = self.file_of(key)
    if p:
      return p.stat().st_size == src.stat().st_size and sha1_b32_file(p) == sha
    return self.store.row("downloadinfos", key).get("sha1") == sha

  def key_for(self, r: dict, src: Path, sha: str) -> tuple[str, str]:
    """(record key, what it is: new, here already, or changed: this address gave another file before)."""
    e = r["election"]
    if r["url"] and (k := self.by_url.get((r["url"], e))):
      if self.store.status("downloadinfos", k) != "success":
        return k, "new"
      return k, "here already" if self.same(k, src, sha) else "changed"
    base = unit(r["ac_no"]) or (f"pc{int(r['pc_no'])}" if re.fullmatch(r"\d+", r["pc_no"]) and int(r["pc_no"]) else None)
    keys = set(self.store.keys())
    mine = [k for k in keys if election_of(k) == e]
    if base is None:  # no constituency given: the next serial, unless its bytes are here
      for k in sorted(mine):
        if re.fullmatch(r"p\d+", k.split(".")[2]) and self.same(k, src, sha):
          return k, "here already"
      n = max([int(m[1]) for k in mine if (m := re.fullmatch(r"p(\d+)", k.split(".")[2]))], default=0) + 1
      return f"{self.st.code}.{e}.p{n}.{self.last}", "new, a serial"
    k, n = f"{self.st.code}.{e}.{base}.{self.last}", 1
    while k in keys:
      if self.store.status("downloadinfos", k) != "success" and not self.store.row("downloadinfos", k).get("sha1"):
        return k, "new"  # listed before, and never given
      if self.same(k, src, sha):
        return k, "here already"
      n += 1
      k = f"{self.st.code}.{e}.{base}-{n}.{self.last}"
    return k, "new" if n == 1 else "new, a second file"

  def take(self, r: dict, src: Path) -> tuple[str, str]:
    sha = sha1_b32_file(src)
    key, what = self.key_for(r, src, sha)
    if not what.startswith("new"):
      return key, what
    ext = sniff(src, src.suffix.lstrip(".").lower() or "pdf")
    dest = self.st.pdf(key, ext)
    place(src, dest, "clone")
    ts, seen = now_utc(), utc(src.stat().st_mtime)
    old = self.store.get("urlinfos", key) or {}
    known = self.st.elections.get(r["election"])
    day = re.search(r"\d{4}-\d{2}-\d{2}", r["election"])
    date = (old.get("record_date") or (known.counted_on if known else "") or r["counted_on"] or (day[0] if day else "")
            or (f"{m[0]}-01-01" if (m := re.search(r"\d{4}", r["election"])) else ts[:10]))
    self.store.put("urlinfos", {**old, "record_key": key, "record_date": date, "source_url": r["url"],
                                "first_seen_utc": old.get("first_seen_utc") or seen, "last_seen_utc": seen, "listed": True,
                                "version_of": None, "election": r["election"], "source_page": r["source_page"],
                                **{c: r[c] for c in ("ac_no", "ac_name", "pc_no", "pc_name", "link_text") if r[c]}})
    dl = self.store.row("downloadinfos", key)
    info = {"name": dest.name, "kind": kind_of(ext), "size": src.stat().st_size, "sha1": sha,
            "from_folder": os.path.relpath(src, self.st.root), "downloaded_at_utc": seen}
    dl.update(status="success", error="", attempts=max(dl.get("attempts", 0), 1), format=ext, size=info["size"], sha1=sha,
              downloaded_at_utc=seen, url_fetched=r["url"], http_status=None, pdf_check="unchecked",
              from_folder=info["from_folder"], next_attempt_after_utc=None, updated_at_utc=ts,
              **({"files": [info]} if self.form == "pslists" else {}))
    self.store.put("downloadinfos", dl)
    if r["url"]:
      self.by_url[(r["url"], r["election"])] = key
    self.rows.setdefault(r["election"], []).append({"record_key": key, **r})
    if what != "new":
      self.new_keys.append(f"  {(r['url'] or key)!r}: {key}   # {(r['link_text'] or r['ac_name'] or src.name)[:90]}")
    return key, what

  def save(self) -> None:
    self.store.save()
    conf = self.st.imported / "config" / self.form
    for e, rows in self.rows.items():
      add_to_manifest(conf / "manifests" / f"{e}.csv", rows, self.form)
    if self.new_keys and self.form == "form20":
      add_keys(conf / "record_keys.yml", self.new_keys)


def add_to_manifest(path: Path, rows: list[dict], form: str) -> None:
  """The new sources' lines after the list's own, in its columns; a list not there yet takes its neighbours' columns."""
  old: list[dict] = []
  cols: list[str] = []
  like = path if path.exists() else next(iter(sorted(path.parent.glob("*.csv"))), None)
  if like:
    with like.open(newline="", encoding="utf-8") as fh:
      rd = csv.DictReader(fh)
      cols = list(rd.fieldnames or [])
      old = list(rd) if path.exists() else []
  if not cols:
    cols = ["record_key", *[c for c in fetching.COLUMNS if c not in ("form", "error")]]
  by_hand = set(cols) <= set(KEPT_BY_HAND)  # Maharashtra's lists, which make register reads
  out = []
  for r in rows:
    line = {**r, "category": form, "year": r["election"][-4:], "page": r["source_page"], "status": "downloaded",
            "source_name": r["link_text"], "note": "" if not by_hand else r["link_text"]}
    out.append({c: line.get(c, "") for c in cols})
  path.parent.mkdir(parents=True, exist_ok=True)
  part = path.with_name(path.name + ".part")
  with part.open("w", newline="", encoding="utf-8") as fh:
    w = csv.DictWriter(fh, fieldnames=cols, lineterminator="\n")
    w.writeheader()
    w.writerows(old + out)
  part.replace(path)


def add_keys(path: Path, lines: list[str]) -> None:
  """The serials and second files among record_keys.yml's by_url, for a person to rename."""
  text = path.read_text(encoding="utf-8") if path.exists() else "by_url: {}\nearlier_versions: {}\n"
  if re.search(r"^by_url:\s*(\{\s*\})?\s*(#.*)?$", text, re.M):
    text = re.sub(r"^by_url:\s*(\{\s*\})?\s*(#.*)?$", lambda _: "by_url:\n" + "\n".join(lines), text, count=1, flags=re.M)
  else:
    text = text.rstrip("\n") + "\nby_url:\n" + "\n".join(lines) + "\n"
  path.parent.mkdir(parents=True, exist_ok=True)
  path.write_text(text, encoding="utf-8")


def take(st, folder: Path) -> list[dict]:
  """The folder's files taken in: a line each of its manifest, with its record key and what was done."""
  rows = fetching.read(folder / "manifest.csv")
  for n, r in enumerate(rows, 2):  # all looked at before the first is taken
    where = f"{folder / 'manifest.csv'} line {n}"
    if r["form"] not in ("", "form20", "pslist"):
      raise SystemExit(f"{where}: form {r['form']!r} is neither form20 nor pslist")
    if not ELECTION_RE.match(r["election"]):
      raise SystemExit(f"{where}: {r['election']!r} is not an election (ge-2024, ae-2026, ab-2025, gb-2025) or a list (rev-2026-10-29)")
    src = (folder / r["path"]).resolve()
    if r["path"] and (not src.is_relative_to(folder) or not src.is_file()):
      raise SystemExit(f"{where}: no file {r['path']!r} in {folder}")
  taken: dict[str, Taken] = {}
  out = []
  for r in rows:
    if not r["path"]:
      out.append({**r, "record_key": "", "what": "not given", "why": r["error"]})
      continue
    form = "pslists" if r["form"] == "pslist" else "form20"
    if form not in taken:
      taken[form] = Taken(st, form)
    t = taken[form]
    key, what = t.take(r, (folder / r["path"]).resolve())
    out.append({**r, "record_key": key, "what": what,
                "why": "the address gave another file before: not replaced, a person decides" if what == "changed" else ""})
  for t in taken.values():
    t.save()
  return out


# ------------------------------------------------------------------------------------------------ 2, 3. read, and OCR
def alone(st) -> None:
  """Not beside a run of the scripts (they write the same import/pdfs.txt), nor while this state is being checked in."""
  if subprocess.run(["pgrep", "-f", "docflow run"], capture_output=True).returncode == 0:
    raise SystemExit("add: another docflow run is going on; let it finish first")
  for busy in (st.root.parent / f"text_run/checkin/busy.{st.code}/pid", st.root.parent / f"ec-form20/text_run/checkin/busy.{st.code}/pid"):
    if busy.exists() and subprocess.run(["ps", "-p", busy.read_text().strip()], capture_output=True).returncode == 0:
      raise SystemExit(f"add: {st.code} is being checked in; let it finish first")


def docflow() -> list[str]:
  return shlex.split(os.environ.get("DOCFLOW", "docflow"))


def record(task: Path, key: str) -> dict:
  p = task / "output" / f"{key}.pdf.status.json"
  return json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}


def read_forms(st, task: Path, keys: list[str], jobs: int) -> None:
  """The free steps over these Forms alone; import/pdfs.txt has the Forms it had, and these, after."""
  (task / "logs").mkdir(parents=True, exist_ok=True)
  (st.root / "export/form20/build_doc_/responses").mkdir(parents=True, exist_ok=True)
  if not (task / "responses").is_symlink() and not (task / "responses").exists():
    (task / "responses").symlink_to("../../../export/form20/build_doc_/responses")
  lst = st.imported / "pdfs.txt"
  before = {f"{s}/form20/{e}/{k}" for s, e, k in listed(st.root)}
  now = [f"{st.code}/form20/{election_of(k)}/{k}" for k in keys]
  env = {**os.environ, "DOCFLOW": shlex.join(docflow()), "DOCFLOW_DEFER": str(task / "logs/deferred.jsonl"),
         "DOCFLOW_SAVES": "once", "DOCFLOW_CHUNK": "5"}
  # a source with the bytes of another has a link and no record: docflow would note it again in the other's GovDoc file
  aside = {p: os.readlink(p) for p in (task / "input").rglob("*.pdf") if p.is_symlink() and p.stem not in keys and not record(task, p.stem)}
  for p in aside:
    p.unlink()
  try:
    lst.write_text("# make add: these Forms\n" + "".join(f"{x}\n" for x in now), encoding="utf-8")
    with (task / "logs/info.input.log").open("w") as log:
      if subprocess.run([*docflow(), "input", "src/flow.yml", "--from", "../../../import"], cwd=task, stdout=log, stderr=log, env=env).returncode:
        raise SystemExit(f"add: docflow input failed: {task}/logs/info.input.log")
    with (task / "logs/jobs.add.log").open("w") as log:
      rc = subprocess.run([sys.executable, "-m", "ecform20.jobs", "--jobs", str(jobs)], cwd=task, stdout=log, stderr=log, env=env).returncode
    if rc:
      raise SystemExit(f"add: the reading stopped ({rc}): {task}/logs/jobs.add.log; make add again goes on")
  finally:
    for p, to in aside.items():
      p.symlink_to(to)
    every = sorted(before | set(now))
    lst.write_text(f"# {len(every)} Forms\n" + "".join(f"{x}\n" for x in every), encoding="utf-8")


def twins(st, task: Path, keys: list[str]) -> dict[str, str]:
  """The Forms docflow has no record of because their bytes are another's: {key: the other, which has one}."""
  t = Taken(st, "form20")
  by_sha: dict[str, str] = {}
  for k in t.store.keys():
    if (sha := t.store.row("downloadinfos", k).get("sha1")) and record(task, k):
      by_sha.setdefault(sha, k)
  return {k: by_sha[sha] for k in keys if not record(task, k) and (sha := t.store.row("downloadinfos", k).get("sha1")) in by_sha}


def ocr(st, task: Path, keys: list[str], pay: bool, most: float) -> str:
  """The waiting Forms' price, or with pay their strips sent and awaited; docflow's own words on it."""
  files = task / "logs/add.files"
  files.write_text("".join(f"{record(task, k)['file_id']}\n" for k in keys), encoding="utf-8")
  cmd = [*docflow(), "run", "src/flow.yml", "--batches", "--files", str(files), "--progress", "off"]
  if pay:
    cmd += ["--pay", "indic", "--batch-wait", os.environ.get("WAIT", "12h"), "--max-cost", str(most)]
    own = next((p for p in (st.root / ".env", st.root.parent / "mh-form20/.env") if p.exists()), None)
    if own and "OCR_API_KEY" not in os.environ:  # IndicOCR's settings, read by uv and never shown
      cmd = ["uv", "run", "--no-project", "--env-file", str(own), "--", *cmd]
  log = task / "logs/info.ocr.log"
  with log.open("w") as fh:
    rc = subprocess.run(cmd, cwd=task, stdout=fh, stderr=subprocess.STDOUT).returncode
  lines = [x.strip() for x in log.read_text(encoding="utf-8", errors="replace").splitlines() if x.strip()]
  told = [x for x in lines if re.search(r"\$\s?\d|not sent", x)]
  if not pay and told and (m := re.search(r"(\d[\d,]*) requests not sent", told[-1])):
    from docflow import batch  # the price docflow itself goes by
    n = int(m[1].replace(",", ""))
    return f"{n:,} strips, about ${n * batch.INDIC_PRICE + -(-n // batch.INDIC_CHUNK) * batch.INDIC_START:.2f}"
  if rc > 1 and (pay or not told):
    say(f"  the OCR stopped (code {rc}): {log}")
  return (told or lines or ["nothing said"])[-1]


# ----------------------------------------------------------------------------------------------- 4. the votes, checked
def finish(st, task: Path, elections: list[str], done: bool) -> None:
  env = dict(os.environ)
  if done:
    with (task / "logs/add.export.log").open("w") as log:
      if subprocess.run([*docflow(), "export", "src/flow.yml"], cwd=task, stdout=log, stderr=log).returncode:
        raise SystemExit(f"add: docflow export failed: {task}/logs/add.export.log")

  def own(module: str, *args: str) -> None:
    if subprocess.run([sys.executable, "-m", f"ecform20.{module}", *args], cwd=st.root, env=env).returncode:
      raise SystemExit(f"add: ecform20 {module} failed")
  own("cli", "layout")
  if done:
    own("cli", "csv", *elections)
    if any(int(m[0]) >= 2014 for e in elections if (m := re.search(r"\d{4}", e))):
      own("checks", str(task.relative_to(st.root)))


def results(st, task: Path, lines: list[dict], same: dict[str, str]) -> None:
  """Each line's status and its constituency's check, from the records and the CSVs' summaries."""
  checks: dict[tuple[str, str], dict] = {}
  for e in {r["election"] for r in lines}:
    p = st.root / "csv" / e / "summary.csv"
    if p.exists():
      with p.open(encoding="utf-8", newline="") as fh:
        checks.update({(e, r["unit"]): r for r in csv.DictReader(fh)})
  for r in lines:
    r.setdefault("status", "")
    r.setdefault("check", "")
    key = r["record_key"]
    if not key or r["form"] == "pslist":
      continue
    if not (st.pdf(key).exists() or record(task, key)):
      r["status"], r["why"] = "not read", r["why"] or "not a PDF"
      continue
    if key in same:
      r["status"], r["why"] = "same file", f"the bytes of {same[key]}: the site gives one file for both"
      continue
    rec = record(task, key)
    r["status"] = {"done": "read", "waiting": "waiting for OCR"}.get(rec.get("status"), rec.get("status") or "not read")
    if r["status"] == "failed":
      r["why"] = r["why"] or str(rec.get("error") or "docflow failed")[:200]
    c = checks.get((r["election"], re.sub(r"(ac\d+)-\d+$", r"\1", key.split(".")[2])))
    if c and r["status"] == "read":
      r["check"], r["why"] = c["check"], r["why"] or c["why"]


def main(argv: list[str] | None = None) -> int:
  ap = argparse.ArgumentParser(prog="ecform20 add", description="a fetch's files taken in, read and checked")
  ap.add_argument("folder", type=Path, help="import/fetch/<name>, with its manifest.csv")
  ap.add_argument("--pay", action="store_true", help="send the scans to IndicOCR (paid)")
  ap.add_argument("--max-cost", type=float, default=8.0, help="with --pay: dollars, at most (default 8)")
  ap.add_argument("--jobs", type=int, default=max(1, (os.cpu_count() or 2) // 2), help="Forms read side by side")
  ap.add_argument("--only-take", action="store_true", help="only take the files in: nothing read")
  a = ap.parse_args(argv)
  st, folder = load_state(), a.folder.resolve()
  if not (folder / "manifest.csv").exists():
    raise SystemExit(f"add: no manifest.csv in {folder}: the fetch comes first (import/fetch/README.md)")
  alone(st)
  lines = take(st, folder)
  say(f"1. {st.name}: {len(lines)} files listed: " + ", ".join(f"{n} {w}" for w, n in Counter(r["what"] for r in lines).most_common()))
  for r in lines:
    if r["what"] == "changed":
      say(f"   {r['record_key']}: {r['why']} ({r['path']})")
  elections = sorted({r["election"] for r in lines if r["record_key"] and r["form"] != "pslist"})
  if other := [e for e in elections if e not in st.elections]:
    say(f"   not in states.yml yet: {', '.join(other)}; add them there for their counting day and title")
  task = st.task("build_doc_")
  keys = sorted({r["record_key"] for r in lines if r["record_key"] and r["form"] != "pslist"
                 and r["what"] != "changed" and st.pdf(r["record_key"]).exists()})
  if keys:
    from ecform20.imp import pdfinfo
    for e in sorted({election_of(k) for k in keys}):
      pdfinfo.run(Paths(st.root, st.code, st.dataset.split("/")[-1], "form20"), e)
  same: dict[str, str] = {}
  if keys and not a.only_take:
    if not (task / "src/flow.yml").exists():
      raise SystemExit(f"add: {st.code} has no flow yet: set `flow: true` for it in states.yml, then scripts/checkin.sh lay {st.code}")
    same = twins(st, task, keys)
    todo = [k for k in keys if k not in same and record(task, k).get("status") != "done"]
    if new := [k for k in todo if record(task, k).get("status") != "waiting"]:
      say(f"2. reading {len(new)} Forms (free; progress: {task.relative_to(st.root)}/logs/jobs.add.log)")
      read_forms(st, task, new, a.jobs)
      same = twins(st, task, keys)
    else:
      say("2. nothing new to read")
    waiting = [k for k in todo if record(task, k).get("status") == "waiting"]
    if waiting:
      said = ocr(st, task, waiting, a.pay, a.max_cost)
      say(f"3. {len(waiting)} Forms need OCR: {said}")
      if not a.pay:
        say("   nothing sent. To send them: the same command with PAY=1")
    else:
      say("3. no Form needs OCR")
    say("4. the votes and the checks")
    finish(st, task, elections, any(record(task, k).get("status") == "done" for k in keys))
  results(st, task, lines, same)
  with (folder / "added.tsv").open("w", newline="", encoding="utf-8") as fh:
    w = csv.DictWriter(fh, fieldnames=ADDED, delimiter="\t", extrasaction="ignore", lineterminator="\n")
    w.writeheader()
    w.writerows(lines)
  say(f"\n{'':10s}  read  waiting  other   pass  near  fail  cannot")
  for e in sorted({r["election"] for r in lines}):
    mine = [r for r in lines if r["election"] == e]
    s, c = Counter(r["status"] for r in mine), Counter(r["check"] for r in mine)
    rest = len(mine) - s["read"] - s["waiting for OCR"]
    say(f"{e:10s}  {s['read']:4d}  {s['waiting for OCR']:7d}  {rest:5d}   {c['pass']:4d}  {c['near']:4d}  {c['fail']:4d}  {c['cannot']:6d}")
  say(f"each file: {folder / 'added.tsv'}")
  return 0


if __name__ == "__main__":
  sys.exit(main())
