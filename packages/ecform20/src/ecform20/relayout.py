"""``ecform20 relayout``: a repository made before December 20 moved to the layout with the form as a second domain
below the state (the person's decision, December 20; the template's spec §E3, §E5), once. Run from the repository's
top, after the template's update. Only mah-form20 was made before; nothing is run, nothing paid.

  import/pdfs/<state>/<election>/            → import/pdfs/<state>/form20/<election>/
  import/infos/<state>/<election>/           → import/infos/<state>/form20/<election>/
  import/config/manifests/, record_keys.yml  → import/config/form20/            (settings.yml, constituencies/ stay)
  import/pdfs.txt, downloads.txt             lines <state>/<election>/<key> → <state>/form20/<election>/<key>
  flow/build_doc_/                           → flow/form20/build_doc_/
  export/build_doc_/                         → export/form20/build_doc_/
  LFS/ec-form20/                             left as it is (nothing pushed yet: push makes the new paths)

In each Form's status record ``source.path`` (input/pdfs/<state>/form20/…) and in its GovDoc file ``source.url``, and
the status record's ``output`` hashes made again for the new bytes; the output links into export/ made again;
input/'s links left for ``make input`` to make again (the old ones are removed). The steps' stamps are hashes of
content and settings, so ``docflow explain`` shows nothing to run. ``--dry-run`` says what it would do.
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

from ecform20.dataset import GOVDOC
from ecform20.migrate import b32
from ecform20.state import load_state

FORM = "form20"
LINE = re.compile(r"^([a-z]{2,3})/((?:ge|ae|be)-\d{4}|mc-[a-z0-9]+-\d{4})/(\S+)$")


def main(argv: list[str] | None = None) -> int:
  a = argparse.ArgumentParser(prog="ecform20 relayout", description=__doc__.splitlines()[0])
  a.add_argument("--dry-run", action="store_true")
  o = a.parse_args(argv)
  st = load_state()
  root, c = st.root, Counter()

  def move(src: Path, dest: Path, what: str) -> None:
    if not src.exists() and not src.is_symlink():
      return
    if dest.exists():
      sys.exit(f"relayout: {dest.relative_to(root)} is there already: moved before? Nothing more done")
    c[what] += 1
    if not o.dry_run:
      dest.parent.mkdir(parents=True, exist_ok=True)
      os.replace(src, dest)

  # -- import/
  for kind in ("pdfs", "infos"):
    base = root / "import" / kind / st.code
    for d in sorted(base.iterdir()) if base.exists() else []:
      if d.is_dir() and d.name not in ("form20", "pslists"):
        move(d, base / FORM / d.name, f"import/{kind} folders")
  cfg = root / "import" / "config"
  for n in ("manifests", "record_keys.yml"):
    if (cfg / n).exists() and not (cfg / FORM / n).exists():
      move(cfg / n, cfg / FORM / n, "config")
  for n in ("pdfs.txt", "downloads.txt"):
    p = root / "import" / n
    if p.exists():
      lines = p.read_text(encoding="utf-8").splitlines()
      new = [LINE.sub(rf"\1/{FORM}/\2/\3", x) for x in lines]
      if new != lines:
        c[f"import/{n} lines"] += sum(x != y for x, y in zip(lines, new))
        if not o.dry_run:
          p.write_text("".join(f"{x}\n" for x in new), encoding="utf-8")

  # -- flow/ and export/
  for t in sorted(p.parent.parent for p in (root / "flow").glob("*/src/flow.yml")):  # the moves first
    move(t, root / "flow" / FORM / t.name, "tasks")
    move(root / "export" / t.name, root / "export" / FORM / t.name, "export folders")
  if o.dry_run:
    print("relayout (dry run): " + ", ".join(f"{v} {k}" for k, v in sorted(c.items())))
    return 0
  # then the Forms, in the tasks where they are now: what was done already is passed over, so a run cut off goes on
  for t in sorted(p.parent.parent for p in (root / "flow" / FORM).glob("*/src/flow.yml")):
    task = t.name
    tdir, edir = root / "flow" / FORM / task, root / "export" / FORM / task
    from govdoc.util.io import read_json, write_json
    for sp in sorted((tdir / "output").glob("*.status.json")):
      rec = json.loads(sp.read_text(encoding="utf-8"))
      src = rec.get("source") or {}
      path = src.get("path") or ""
      m = re.match(rf"^input/pdfs/{st.code}/(?!{FORM}/)(.+)$", path)
      if m:
        src["path"] = f"input/pdfs/{st.code}/{FORM}/{m.group(1)}"
      gp = tdir / "output" / f"{rec['name']}{GOVDOC}"
      target = edir / gp.name
      if gp.is_symlink():  # an output link into export/: the folders moved, so made again
        gp.unlink()
        if target.exists():
          gp.symlink_to(os.path.relpath(target, gp.parent))
      real = target if target.exists() else (gp if gp.exists() and not gp.is_symlink() else None)
      if real is not None:
        d = read_json(real)
        url = (d.get("source") or {}).get("url") or ""
        um = re.match(rf"^(file://.*/import/pdfs/{st.code}/)(?!{FORM}/)(.+)$", url)
        if um:
          d["source"]["url"] = f"{um.group(1)}{FORM}/{um.group(2)}"
          write_json(real, d)
          c["GovDoc files"] += 1
        data = real.read_bytes()
        if rec.get("output"):
          rec["output"].update(sha256=hashlib.sha256(data).hexdigest(), sha1=b32(data), size=len(data))
      text = json.dumps(rec, indent=1, ensure_ascii=False) + "\n"
      if sp.read_text(encoding="utf-8") != text:
        sp.write_text(text, encoding="utf-8")
        c["status records"] += 1
    link = tdir / "responses"
    want = Path("../../../export") / FORM / task / "responses"
    if link.is_symlink() and Path(os.readlink(link)) != want:
      link.unlink()
      link.symlink_to(want)
    inp = tdir / "input" / "pdfs" / st.code
    for d in sorted(inp.iterdir()) if inp.exists() else []:
      if d.is_dir() and d.name != FORM:
        shutil.rmtree(d)  # links only; make input makes them again under form20/
        c["input folders of links removed"] += 1
  print("relayout: " + (", ".join(f"{v} {k}" for k, v in sorted(c.items())) or "nothing left to do"))
  return 0


if __name__ == "__main__":
  sys.exit(main())
