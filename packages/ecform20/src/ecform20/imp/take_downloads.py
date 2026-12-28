"""``ecform20 take_downloads --from <data_ec_form20>/<code>form20/data`` (make take_downloads FROM=…): one state's
downloads (the shared downloader's ``download_pdfs.py`` and ``download_polling_stations.py``) laid out in its import
folder (the template's spec §E3, §E5, §E16), the files cloned, nothing else changed in the downloads:

  <data>/manifest.csv, form20/<election>/<year>/<file>          the Form 20s and the downloader's list of them
  <data>/polling_stations/<list>/<when>/AC001_<name>.csv, pdf/  each published list of polling stations

  import/<kind>/<state>/form20/<part>/<key>.<ext>      a Form 20 (kind: pdfs, xls, xlsx, html: the file's own)
  import/<kind>/<state>/pslists/<part>/<key>.<ext>     a list of polling stations (csv, pdfs, xlsx)
  import/infos/<state>/<form>/<part>/urlinfos.jsonl, downloadinfos.jsonl
  import/config/<form>/manifests/<part>.csv            the downloader's rows, each with its key
  import/config/<form>/record_keys.yml                 the keys a person may rename (serials, second files)
  import/logs/take_downloads.tsv                       each file's source and place

**Partitions** (the person's decisions, December 20): an election, ``ae-``/``ge-``/``ab-``/``gb-`` and its year
(``ab-unknown`` for a by-election the site gives no year for); a list of polling stations by its own name,
``rev-<date or name>`` (``rev-2024-10-29``, ``rev-2025-01-10-final``, ``rev-current``), ``ae-2026``, ``ge-2024``,
``counts-2009-2027``. **Units:** ``ac<n>`` when the constituency is known, else ``pc<n>``, else a serial ``p1, p2…``
in the order of their URLs (file names for the lists), each in record_keys.yml with the site's words for it, for a
person to rename; a second file of one unit is ``<unit>-2``. **record_date:** the election's counting day when known,
else the first day of its year; a list's date (or, ``rev-current``, the day it was read).

**Files:** ``--files clone`` (APFS clones, ``cp -c``: no disk used; the default on a Mac), ``copy``, ``link``, or
``none`` (only the infos and the plan). ``--hash``: each file's SHA-1 into downloadinfos (read once). A file
already in place with the same size is left. The CSVs of a list with PDFs were read from them by the downloader
(``made_from: pdf``); without, they are the site's table as served (``made_from: page``). The downloader's combined
``polling_stations.csv`` is left out (made from the others).
"""

from __future__ import annotations

import copy
import csv
import io
import os
import re
import shutil
import subprocess
import sys
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path

from ecform20.imp.lib.hashes import sha1_b32_file
from ecform20.imp.lib.infos import InfoStore, now_utc
from ecform20.imp.lib.paths import Paths
from ecform20.state import kind_of, load_state, unit

ELECTION = {"assembly": "ae", "parliament": "ge", "assembly_bye": "ab", "parliament_bye": "gb"}
LIST = {"assembly": "ae", "parliament": "ge", "revision": "rev", "counts": "counts"}
AC_FILE = re.compile(r"^AC0*(\d+)(?:[_\-.]|$)", re.I)
LEFT_OUT = {"polling_stations.csv", "manifest.csv", "source.txt", ".DS_Store"}


def slug(s: str) -> str:
  return re.sub(r"-+", "-", re.sub(r"[^a-z0-9]+", "-", s.lower())).strip("-") or "unknown"


def part_of_election(election: str, year: str) -> str:
  y = year if re.fullmatch(r"\d{4}", year or "") else "unknown"
  return f"{ELECTION.get(election, slug(election))}-{y}"


def part_of_list(top: str, when: str) -> str:
  if top == ".":
    return "rev-current"
  code = LIST.get(top, slug(top))
  if code in ("ae", "ge") and re.fullmatch(r"\d{4}", when):
    return f"{code}-{when}"
  return f"{code}-{slug(when)}"


def sniff(path: Path, default: str) -> str:
  """The extension from the file's first bytes (import.md §I4a), else the name's."""
  try:
    head = path.open("rb").read(8)
  except OSError:
    return default
  if head.startswith(b"%PDF"):
    return "pdf"
  if head.startswith(b"PK\x03\x04"):
    return "xlsx" if default in ("xlsx", "xls") else default
  if head.startswith(b"\xd0\xcf\x11\xe0"):
    return "xls"
  if head.lstrip()[:1] == b"<":
    return "html"
  return default


def utc(ts: float) -> str:
  return datetime.fromtimestamp(ts, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def place(src: Path, dest: Path, how: str) -> str:
  """The file into its place; what was done."""
  if dest.exists() or dest.is_symlink():
    if dest.is_symlink() or dest.stat().st_size == src.stat().st_size:
      return "here already"
    raise SystemExit(f"take_downloads: {dest} is here with another size than {src}: a person's decision")
  if how == "none":
    return "planned"
  dest.parent.mkdir(parents=True, exist_ok=True)
  if how == "link":
    dest.symlink_to(src.resolve())
  elif how == "clone":
    r = subprocess.run(["cp", "-c", str(src), str(dest)], capture_output=True)
    if r.returncode != 0:  # not APFS, or not a Mac: a copy
      shutil.copy2(src, dest)
  else:
    shutil.copy2(src, dest)
  return "placed"


class Take:
  def __init__(self, root: Path, data: Path, how: str, hash_: bool):
    self.st = load_state(root)
    self.data, self.how, self.hash = data.resolve(), how, hash_
    self.c: Counter = Counter()
    self.plan: list[str] = []
    self.ts = now_utc()
    self.rel_base = self.data.parent.parent  # data_ec_form20/
    self.made: set[str] = set()
    self.fetched: set[str] = set()  # the keys make add took in (ecform20/add.py): not this program's, left as they are
    self.stale: list[str] = []

  def given(self, form: str) -> dict:
    """The keys a person set in record_keys.yml: by_url (Form 20s: URL → key) and named (lists: key → file)."""
    import yaml
    p = self.st.imported / "config" / form / "record_keys.yml"
    data = (yaml.safe_load(p.read_text(encoding="utf-8")) if p.exists() else None) or {}
    return {"by_url": dict(data.get("by_url") or {}), "named": {v: k for k, v in (data.get("named") or {}).items()}}

  def paths(self, form: str) -> Paths:
    return Paths(self.st.root, self.st.code, self.st.dataset.split("/")[-1], form)

  def record_date(self, part: str, fallback: str = "") -> str:
    e = self.st.elections.get(part)
    if e and e.record_date:
      return e.record_date
    m = re.search(r"(\d{4})-(\d{2})-(\d{2})", part)
    if m:
      return m.group(0)
    m = re.search(r"\d{4}", part)
    return f"{m.group(0)}-01-01" if m else fallback

  def put_file(self, store: InfoStore, key: str, src: Path, ext: str, extra: dict) -> dict:
    dest = self.st.imported / self.st.pdf_rel(key, ext)
    self.c[f"files {place(src, dest, self.how)}"] += 1
    self.plan.append(f"{src}\t{dest}")
    info = {"name": dest.name, "kind": kind_of(ext), "size": src.stat().st_size,
            "from_folder": str(src.relative_to(self.rel_base)), "downloaded_at_utc": utc(src.stat().st_mtime),
            **extra}
    if self.hash:
      info["sha1"] = sha1_b32_file(src)
    return info

  def keep_time(self, store: InfoStore, dl: dict, before: dict) -> dict:
    """The row, with the time it had when only a hash is new: a source that did not change is not measured again
    (pdfinfo goes by this time), and a run again changes nothing in git."""
    def same(r: dict) -> dict:
      return {**{k: v for k, v in r.items() if k not in ("updated_at_utc", "sha1", "files")},
              "files": [{k: v for k, v in f.items() if k != "sha1"} for f in r.get("files") or []]}
    if before.get("updated_at_utc") and same(dl) == same(before):
      dl["updated_at_utc"] = before["updated_at_utc"]
    return dl

  # ---------------------------------------------------------------------------------------------- the Form 20s
  def form20(self) -> None:
    m = self.data / "manifest.csv"
    if not m.exists():
      return
    rows = [r for r in csv.DictReader(m.open(encoding="utf-8", errors="replace"))]
    other = Counter(r.get("category") for r in rows if r.get("category") != "form20")
    for k, n in other.items():
      self.c[f"left out: {k} (not Form 20)"] += n
    rows = [r for r in rows if r.get("category") == "form20"]
    by_part: dict[str, list[dict]] = defaultdict(list)
    for r in rows:
      seg = (r.get("path") or "").split("/")
      year = seg[2] if len(seg) > 3 and seg[0] == "form20" else (r.get("year") or "")
      by_part[part_of_election(r.get("election") or "", year)].append(r)
    paths = self.paths("form20")
    store = InfoStore(paths).load(kinds=("urlinfos", "downloadinfos"))
    self.fetched = {k for k in store.keys() if str(store.row("downloadinfos", k).get("from_folder") or "").startswith("import/fetch/")}
    by_hand: list[str] = []
    given = self.given("form20")["by_url"]
    for part, prs in sorted(by_part.items()):
      used: Counter = Counter()
      serial = 0
      prs.sort(key=lambda r: (r.get("url") or "", r.get("path") or ""))
      out_rows = []
      for r in prs:
        u = unit(r.get("ac_no") or "")
        if u is None and re.fullmatch(r"\d+", (r.get("pc_no") or "").strip()):
          u = f"pc{int(r['pc_no'])}"
        named = u is None
        if named:
          serial += 1
          u = f"p{serial}"
        used[u] += 1
        if used[u] > 1:
          u, named = f"{u}-{used[u]}", True
        key = f"{self.st.code}.{part}.{u}.form20"
        if r.get("url") in given:  # a key a person gave it (record_keys.yml) stays
          key, named = given[r["url"]], True
        words = (r.get("link_text") or r.get("source_name") or r.get("group") or "").strip()
        if named:
          by_hand.append(f"  {r.get('url')!r}: {key}   # {words[:90]} ({(r.get('path') or '').rsplit('/', 1)[-1][:60]})")
        out_rows.append({"record_key": key, **r})
        self.made.add(key)
        src = self.data / (r.get("path") or "")
        fields = {k: (r.get(k) or "") for k in ("ac_no", "ac_name", "pc_no", "pc_name", "district", "date", "group",
                                                 "source_name", "link_text") if r.get(k)}
        old = store.get("urlinfos", key) or {}
        seen = old.get("first_seen_utc") or (utc(src.stat().st_mtime) if src.is_file() else self.ts)
        store.put("urlinfos", {**old, "record_key": key,
                               # no year known: the day it was first taken in, kept from then on
                               "record_date": self.record_date(part, old.get("record_date") or self.ts[:10]),
                               "source_url": r.get("url") or "", "first_seen_utc": seen,
                               "last_seen_utc": old.get("last_seen_utc") or seen, "listed": True, "version_of": None,
                               "election": part, "source_page": r.get("page") or "", **fields})
        dl = store.row("downloadinfos", key)
        before = copy.deepcopy(dl)
        ok = (r.get("status") in ("exists", "downloaded")) and src.is_file()
        if not ok:
          dl.update(status="failed" if r.get("status") != "skipped" else "not_attempted",
                    error=(r.get("error") or r.get("status") or "not on disk")[:300], attempts=1,
                    url_fetched=r.get("url") or "", updated_at_utc=self.ts)
          store.put("downloadinfos", self.keep_time(store, dl, before))
          self.c["Form 20s the site did not give"] += 1
          continue
        ext = sniff(src, src.suffix.lstrip(".").lower() or "pdf")
        info = self.put_file(store, key, src, ext, {})
        dl.update(status="success", error="", attempts=max(dl.get("attempts", 0), 1), format=ext,
                  size=info["size"], downloaded_at_utc=info["downloaded_at_utc"], url_fetched=r.get("url") or "",
                  http_status=None, pdf_check="unchecked", from_folder=info["from_folder"],
                  next_attempt_after_utc=None, updated_at_utc=self.ts, **({"sha1": info["sha1"]} if "sha1" in info else {}))
        store.put("downloadinfos", self.keep_time(store, dl, before))
        self.c["Form 20s"] += 1
      self.write_manifest("form20", part, out_rows)
    self.c["infos files written (form20)"] += store.save()
    self.stale += [k for k in store.keys() if k not in self.made | self.fetched]
    by_hand += [f"  {url!r}: {k}" for url, k in given.items() if k in self.fetched - self.made]
    self.write_record_keys("form20", by_hand)

  # -------------------------------------------------------------------------------- the lists of polling stations
  def pslists(self) -> None:
    base = self.data / "polling_stations"
    if not base.is_dir():
      return
    lists: dict[Path, tuple[str, str]] = {}
    if any(p.suffix == ".csv" for p in base.glob("*.csv")):
      lists[base] = (".", "")
    for top in sorted(p for p in base.iterdir() if p.is_dir() and p.name != "pdf"):
      for when in sorted(p for p in top.iterdir() if p.is_dir() and p.name != "pdf"):
        lists[when] = (top.name, when.name)
    paths = self.paths("pslists")
    store = InfoStore(paths).load(kinds=("urlinfos", "downloadinfos"))
    self.fetched = {k for k in store.keys() if str(store.row("downloadinfos", k).get("from_folder") or "").startswith("import/fetch/")}
    by_hand: list[str] = []
    given = self.given("pslists")["named"]
    for folder, (top, when) in sorted(lists.items()):
      part = part_of_list(top, when)
      src_txt = folder / "source.txt"
      title, page, read = "", "", ""
      if src_txt.exists():
        lines = [x.strip() for x in src_txt.read_text(encoding="utf-8", errors="replace").splitlines()]
        title, page = (lines + ["", ""])[0], (lines + ["", ""])[1]
        read = next((re.search(r"\d{4}-\d{2}-\d{2}", x).group(0) for x in lines if re.search(r"read \d{4}-\d{2}-\d{2}", x)), "")
      man = {}
      if (folder / "manifest.csv").exists():
        for r in csv.DictReader((folder / "manifest.csv").open(encoding="utf-8-sig", errors="replace")):
          man[(r.get("file") or "").strip()] = r
      pdf_dir = folder / "pdf"
      pdfs = sorted(p for p in pdf_dir.iterdir() if p.is_file() and p.name not in LEFT_OUT) if pdf_dir.is_dir() else []
      csvs = sorted(p for p in folder.iterdir() if p.is_file() and p.suffix.lower() == ".csv"
                    and p.name not in LEFT_OUT)
      self.c["lists' combined polling_stations.csv left out"] += int((folder / "polling_stations.csv").exists())
      self.c["unfinished downloads left out (.part)"] += sum(1 for d in (folder, pdf_dir) if d.is_dir()
                                                             for q in d.iterdir() if q.name.endswith(".part"))
      files = [(p, "page" if not pdfs else "pdf") for p in csvs] + [(p, "") for p in pdfs]
      units: dict[str, list[tuple[Path, str]]] = defaultdict(list)
      serial: dict[str, str] = {}
      for p, made in files:
        if p.name.endswith(".part"):
          self.c["unfinished downloads left out (.part)"] += 1
          continue
        m = AC_FILE.match(p.name)
        if m:
          u = f"ac{int(m.group(1))}"
        else:
          stem = p.stem
          if stem not in serial:
            serial[stem] = f"p{len(serial) + 1}"
          u = serial[stem]
        units[u].append((p, made))
      out_rows = []
      for u, fs in sorted(units.items(), key=lambda x: (x[0][0], int(re.sub(r"\D", "", x[0]) or 0))):
        exts: Counter = Counter()
        for p, made in fs:
          ext = sniff(p, p.suffix.lstrip(".").lower())
          exts[ext] += 1
          uu = u if exts[ext] == 1 else f"{u}-{exts[ext]}"
          key = f"{self.st.code}.{part}.{uu}.pslist"
          if f"{part}/{p.name}" in given:  # a key a person gave it stays
            key = given[f"{part}/{p.name}"]
            uu = key.split(".")[2]
          r = man.get(p.stem) or {}
          if uu.startswith("p") or uu != u or f"{part}/{p.name}" in given:
            by_hand.append(f"  {key}: {part + '/' + p.name!r}   # {title[:60]}")
          url = r.get("url") or (f"{page}#{p.stem}" if page else "")
          old = store.get("urlinfos", key) or {}
          store.put("urlinfos", {**old, "record_key": key,
                                 "record_date": old.get("record_date") or self.record_date(part, read or self.ts[:10]),
                                 "source_url": url, "first_seen_utc": old.get("first_seen_utc") or read or self.ts[:10],
                                 "last_seen_utc": read or self.ts[:10], "listed": True, "version_of": None,
                                 "election": part, "source_page": r.get("source_page") or page, "list_title": title,
                                 **{k: r[k] for k in ("district_no", "district", "ac_no", "ac_name") if r.get(k)}})
          dl = store.row("downloadinfos", key)
          before = copy.deepcopy(dl)
          info = self.put_file(store, key, p, ext, {"made_from": made} if made else {})
          files_ = [f for f in (dl.get("files") or []) if f.get("name") != info["name"]] + [info]
          first = next((f for f in files_ if f["kind"] != "csv"), files_[0])
          dl.update(status="success", error="", attempts=max(dl.get("attempts", 0), 1),
                    format=first["name"].split(".pslist.", 1)[1], size=first["size"],
                    downloaded_at_utc=first["downloaded_at_utc"], url_fetched=url, http_status=None,
                    pdf_check="unchecked", from_folder=first["from_folder"], files=files_,
                    next_attempt_after_utc=None, updated_at_utc=self.ts,
                    **({"sha1": first["sha1"]} if "sha1" in first else {}))
          store.put("downloadinfos", self.keep_time(store, dl, before))
          out_rows.append({"record_key": key, "file": str(p.relative_to(self.data)), "made_from": made, **r})
          self.made.add(key)
          self.c["list files"] += 1
      self.write_manifest("pslists", part, out_rows)
      self.c["lists"] += 1
    self.c["infos files written (pslists)"] += store.save()
    self.stale += [k for k in store.keys() if k not in self.made | self.fetched]
    self.write_record_keys("pslists", by_hand, lists=True)

  # ------------------------------------------------------------------------------------------------- the config
  def write_manifest(self, form: str, part: str, rows: list[dict]) -> None:
    if not rows:
      return
    out = self.st.imported / "config" / form / "manifests" / f"{part}.csv"
    out.parent.mkdir(parents=True, exist_ok=True)
    if out.exists() and self.fetched:  # the lines of the files make add took in stay
      with out.open(newline="", encoding="utf-8") as fh:
        rows = rows + [r for r in csv.DictReader(fh) if r.get("record_key") in self.fetched - self.made]
    cols: list[str] = []
    for r in rows:
      cols += [k for k in r if k not in cols]
    buf = io.StringIO()
    w = csv.DictWriter(buf, fieldnames=cols, lineterminator="\n", extrasaction="ignore")
    w.writeheader()
    w.writerows(rows)
    out.write_text(buf.getvalue(), encoding="utf-8")

  def write_record_keys(self, form: str, by_hand: list[str], lists: bool = False) -> None:
    out = self.st.imported / "config" / form / "record_keys.yml"
    out.parent.mkdir(parents=True, exist_ok=True)
    head = ("# A person's decisions on keys (template.ec-form20 spec.md §E4, §E16). Written by take_downloads: the\n"
            "# sources with no constituency number got a serial (p1, p2…) and a second file of one unit -2. To give\n"
            "# one a better unit, change its key here and run make take_downloads again.\n")
    if lists:
      text = head + "# The lists' files given a serial, by key (the file's name; the list's title):\n" + \
             ("named:\n" + "\n".join(by_hand) + "\n" if by_hand else "named: {}\n") + "by_url: {}\nearlier_versions: {}\n"
    else:
      text = head + ("by_url:\n" + "\n".join(by_hand) + "\n" if by_hand else "by_url: {}\n") + "earlier_versions: {}\n"
    out.write_text(text, encoding="utf-8")


def run(root: Path, data: Path, how: str = "clone", hash_: bool = False) -> Counter:
  t = Take(root, data, how, hash_)
  t.form20()
  t.pslists()
  log = t.st.imported / "logs" / "take_downloads.tsv"
  log.parent.mkdir(parents=True, exist_ok=True)
  log.write_text("".join(f"{x}\n" for x in t.plan), encoding="utf-8")
  stale = t.st.imported / "logs" / "take_downloads_stale.txt"
  if t.stale:  # keys of an earlier run no download gives now (a key renamed in record_keys.yml): a person removes them
    stale.write_text("".join(f"{k}\n" for k in sorted(t.stale)), encoding="utf-8")
    t.c["keys of an earlier run, not given now (import/logs/take_downloads_stale.txt)"] = len(t.stale)
  elif stale.exists():
    stale.unlink()
  return t.c


if __name__ == "__main__":
  print(run(Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3] if len(sys.argv) > 3 else "none"))
