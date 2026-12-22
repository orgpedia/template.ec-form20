"""``ecform20 migrate --from <mahform20_old>``: the first state's earlier repository moved into this one, once (the
template's spec §E11 3). Run from the new repository's top, after copier made it. The old repository is only read.

Every name and key is made new (``mah.ls2024.ac216.form20`` → ``mah.ge-2024.ac216.form20``, ``2024-06/`` →
``mah/form20/ge-2024/``); nothing else in a file changes:

* the sources: import/pdfs/<YYYY-MM>/<old key>.<ext> → import/pdfs/<state>/form20/<election>/<key>.<ext> (copied; ``--link``
  links them instead, for a trial on a copy);
* the infos: import/infos/<kind>/<YYYY>.jsonl → import/infos/<state>/form20/<election>/<kind>.jsonl (regrouped by the
  election in each key, beside the sources), ``record_key``, ``version_of`` and ``election`` made new;
* the config: the manifests renamed by election, the constituencies, record_keys.yml with its keys made new;
* build_doc_ (into flow/form20/build_doc_): each Form's status record and GovDoc file renamed (``name``, ``source.path``, ``output.path``,
  ``edits_file``; the GovDoc file's ``source.url``), the status record's ``output`` hashes made again for the new
  bytes; the steps' stamps are hashes of content and settings, so they stay; batches.json and the review lists as
  they are (they hold ids, not names); studio.yml's collection the new repository's name;
* the paid answers: export/build_doc_/responses/ copied into export/form20/build_doc_/responses/ with their times (``push`` packs each by its month);
* import/pdfs.txt: the old flow's list (flow/build_doc_/src/sources/pdfs.txt) in the new form.

Not moved: input/ (``make -C flow/form20/build_doc_ input`` links it again), cache/ (free answers), batches/ (the strips
sent), logs. A file already at its new place is left as it is (run again, it does only what is left);
``--dry-run`` counts and writes nothing.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import sys
from collections import Counter
from pathlib import Path

from ecform20.state import election_of, load_state, new_election, new_key

OLD_KEY = re.compile(r"mah\.(?:ls|ac)\d{4}\.[a-z0-9-]+\.form20")
TASK = "build_doc_"
FORM = "form20"


def key_in(text: str) -> str:
  """Every old key in a text made new."""
  return OLD_KEY.sub(lambda m: new_key(m.group(0)), text)


def b32(data: bytes) -> str:
  import base64
  return base64.b32encode(hashlib.sha1(data).digest()).decode()


class Move:
  def __init__(self, old: Path, link: bool, dry: bool):
    self.st = load_state()
    self.old, self.new, self.link, self.dry = old, self.st.root, link, dry
    self.c: Counter = Counter()

  def write(self, dest: Path, data: bytes | str, what: str) -> None:
    if self.dry:
      self.c[what] += 1
      return
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_name(dest.name + ".part")
    tmp.write_bytes(data.encode() if isinstance(data, str) else data)
    tmp.replace(dest)
    self.c[what] += 1

  # ------------------------------------------------------------------------------------------------ the sources
  def pdfs(self) -> None:
    for p in sorted((self.old / "import" / "pdfs").glob("*/*")):
      if not p.is_file() or p.name.endswith(".part") or p.name == ".DS_Store":
        continue
      key, ext = p.name.split(".form20.", 1)
      key = new_key(key + ".form20")
      dest = self.st.pdf(key, ext)
      if dest.exists() or dest.is_symlink():
        self.c["sources already moved"] += 1
        continue
      if self.dry:
        self.c["sources"] += 1
        continue
      dest.parent.mkdir(parents=True, exist_ok=True)
      if self.link:
        dest.symlink_to(p.resolve())
      else:
        shutil.copy2(p, dest)
      self.c["sources"] += 1

  # -------------------------------------------------------------------------------------------------- the infos
  def infos(self) -> None:
    """Each kind's year files regrouped by election: import/infos/<state>/<election>/<kind>.jsonl."""
    by: dict[tuple[str, str], list[dict]] = {}
    for p in sorted((self.old / "import" / "infos").glob("*/*.jsonl")):
      for line in p.read_text(encoding="utf-8").splitlines():
        if not line.strip():
          continue
        row = json.loads(line)
        for f in ("record_key", "version_of"):
          if row.get(f):
            row[f] = new_key(row[f])
        if row.get("election"):
          row["election"] = new_election(row["election"])
        by.setdefault((election_of(row["record_key"]), p.parent.name), []).append(row)
    for (election, kind), rows in sorted(by.items()):
      text = "".join(json.dumps(r, ensure_ascii=False, sort_keys=True) + "\n"
                     for r in sorted(rows, key=lambda r: r["record_key"]))
      left = OLD_KEY.findall(text)
      if left:
        raise SystemExit(f"migrate: {election}/{kind} still names {left[0]} after the move: a field not known here")
      self.write(self.st.imported / "infos" / self.st.code / FORM / election / f"{kind}.jsonl", text, "infos files")

  def config(self) -> None:
    src, dest = self.old / "import" / "config", self.st.imported / "config"
    for p in sorted((src / "manifests").glob("*.csv")):
      self.write(dest / FORM / "manifests" / f"{new_election(p.stem)}.csv", p.read_bytes(), "manifests")
    for p in sorted((src / "constituencies").glob("*.csv")):
      self.write(dest / "constituencies" / p.name, p.read_bytes(), "constituencies")
    rk = src / "record_keys.yml"
    if rk.exists():
      self.write(dest / FORM / "record_keys.yml", key_in(rk.read_text(encoding="utf-8")), "record_keys.yml")

  # ------------------------------------------------------------------------------------------------- build_doc_
  def forms(self) -> None:
    from govdoc.util.io import read_json, write_json
    old_out, new_out = self.old / "flow" / TASK / "output", self.st.task(TASK, FORM) / "output"
    repo = self.new.name
    for sp in sorted(old_out.glob("*.status.json")):
      rec = json.loads(sp.read_text(encoding="utf-8"))
      old_name = rec["name"]
      name = key_in(old_name)
      key = name.removesuffix(".pdf")
      if (new_out / f"{name}.status.json").exists():
        self.c["Forms already moved"] += 1
        continue
      rel = f"input/{self.st.pdf_rel(key)}"
      rec["name"] = name
      rec["source"]["path"] = rel
      if (rec.get("state") or {}).get("edits_file"):
        rec["state"]["edits_file"] = key_in(rec["state"]["edits_file"])
      gp = old_out / f"{old_name}.govdoc.json.zst"
      if gp.is_symlink() or not gp.exists():
        gp = self.old / "export" / TASK / f"{old_name}.govdoc.json.zst"
      if gp.exists():
        d = read_json(gp)
        url = (d.get("source") or {}).get("url") or ""
        m = re.match(r"^(file://.*/)[^/]+/import/pdfs/[^/]+/[^/]+$", url)
        if m:
          d["source"]["url"] = f"{m.group(1)}{repo}/import/{self.st.pdf_rel(key)}"
        dest = new_out / f"{name}.govdoc.json.zst"
        if not self.dry:
          dest.parent.mkdir(parents=True, exist_ok=True)
          write_json(dest, d)
          data = dest.read_bytes()
          rec["output"].update(path=f"output/{name}.govdoc.json.zst", sha256=hashlib.sha256(data).hexdigest(),
                               sha1=b32(data), size=len(data))
        self.c["GovDoc files"] += 1
      else:
        self.c["Forms with no GovDoc file"] += 1
      for extra in sorted(old_out.glob(f"{old_name}.*")):
        if extra.name.endswith((".status.json", ".govdoc.json.zst")):
          continue
        self.write(new_out / key_in(extra.name), key_in(extra.read_text(encoding="utf-8")), "other files of a Form")
      self.write(new_out / f"{name}.status.json", json.dumps(rec, indent=1, ensure_ascii=False) + "\n",
                 "status records")

  def task_files(self) -> None:
    old, new = self.old / "flow" / TASK, self.st.task(TASK, FORM)
    for f in ("batches.json", "review/sample.docs", "review/rows.docs", "review/unread.docs", "review/no_table.docs"):
      if (old / f).exists():
        self.write(new / f, key_in((old / f).read_text(encoding="utf-8")), "task files")
    sy = old / "review" / "studio.yml"
    if sy.exists():
      text = re.sub(r"^collection: .*$", f"collection: {self.new.name}", sy.read_text(encoding="utf-8"), flags=re.M)
      self.write(new / "review" / "studio.yml", text, "task files")
    for p in sorted((old / "conf").rglob("*")) if (old / "conf").exists() else []:
      if p.is_file():
        self.write(new / "conf" / key_in(str(p.relative_to(old / "conf"))), key_in(p.read_text(encoding="utf-8")),
                   "edits")

  def answers(self) -> None:
    src = self.old / "export" / TASK / "responses"
    dest = self.st.export_dir(TASK, FORM) / "responses"
    for p in sorted(src.glob("*/*.json")):
      d = dest / p.parent.name / p.name
      if d.exists():
        self.c["answers already here"] += 1
        continue
      if not self.dry:
        d.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(p, d)  # the time too: push packs an answer into the month of its file's time
      self.c["paid answers"] += 1
    if not self.dry:
      link = self.st.task(TASK, FORM) / "responses"
      if not link.is_symlink():
        link.parent.mkdir(parents=True, exist_ok=True)
        link.symlink_to(Path("../../../export") / FORM / TASK / "responses")

  def listing(self) -> None:
    src = self.old / "flow" / TASK / "src" / "sources" / "pdfs.txt"
    if not src.exists():
      return
    lines = []
    for line in src.read_text(encoding="utf-8").splitlines():
      line = line.split("#", 1)[0].strip()
      if line:
        key = new_key(line.rsplit("/", 1)[-1])
        lines.append(f"{self.st.code}/{FORM}/{election_of(key)}/{key}")
    head = f"# {len(lines)} Forms: mahform20_old's flow list (flow/build_doc_/src/sources/pdfs.txt), moved\n"
    self.write(self.st.imported / "pdfs.txt", head + "".join(f"{x}\n" for x in sorted(lines)), "pdfs.txt")


def main(argv: list[str] | None = None) -> int:
  a = argparse.ArgumentParser(prog="ecform20 migrate", description=__doc__.splitlines()[0])
  a.add_argument("--from", dest="old", required=True, type=Path, help="the old repository (mahform20_old)")
  a.add_argument("--link", action="store_true", help="link the sources instead of copying them (a trial)")
  a.add_argument("--dry-run", action="store_true")
  a.add_argument("--only", choices=("pdfs", "infos", "config", "forms", "task_files", "answers", "listing"),
                 action="append", help="only these parts (repeatable)")
  o = a.parse_args(argv)
  m = Move(o.old.expanduser().resolve(), o.link, o.dry_run)
  if m.st.code != "mah":
    sys.exit("migrate: only for Maharashtra (mahform20_old's keys are mah.<old election>…)")
  for part in o.only or ("config", "infos", "listing", "pdfs", "forms", "task_files", "answers"):
    getattr(m, part)()
  print(("migrate (dry run): " if o.dry_run else "migrate: ") + ", ".join(f"{v} {k}" for k, v in sorted(m.c.items())))
  return 0


if __name__ == "__main__":
  sys.exit(main())
