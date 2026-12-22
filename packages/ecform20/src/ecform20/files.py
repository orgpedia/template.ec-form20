"""The file ids of build_doc_'s Forms, from their status records, for `docflow run --files`: every Form, or one
election's (`--election ae-2024`), or only those with pages left to OCR (`--unread`).

    python -m ecform20.files --election ae-2024 > logs/ocr.files        from flow/form20/build_doc_
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path


def main(argv: list[str] | None = None) -> int:
  a = argparse.ArgumentParser(description=__doc__.splitlines()[0])
  a.add_argument("--election", action="append", help="ae-2024, ge-2019…: only these elections' Forms (repeatable)")
  a.add_argument("--unread", action="store_true", help="only the Forms with a page whose text layer is bad")
  o = a.parse_args(argv)
  n = 0
  for p in sorted(Path("output").glob("*.status.json")):
    r = json.loads(p.read_text(encoding="utf-8"))
    name = r.get("name") or ""
    if not r.get("file_id") or (o.election and name.split(".")[1:2] and name.split(".")[1] not in o.election):
      continue
    if o.unread and not (r.get("image_pages") or ((r.get("issues") or {}).get("by_code") or {}).get("core:text_left")):
      continue
    print(r["file_id"])
    n += 1
  print(f"files: {n} Forms", file=sys.stderr)
  return 0


if __name__ == "__main__":
  sys.exit(main())
