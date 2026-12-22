"""Each Form 20's constituency figures, for the Open Booth Data site: from build_doc_'s GovDoc files, the station rows
read as `f20_check` reads them (the table cells in order, arith.py's third version), and for each Form:

  stations       its station rows (one a polling station)
  stations_ok    those whose candidates add up to the valid votes
  candidates     the candidates' run in a row that adds up (the most common length; with NOTA from 2013 on)
  valid_votes    the valid votes of the stations that add up (postal votes are not station rows)
  votes          the valid votes of every station row that has them (a row that does not add up still has its number)

Written to review/f20_acs.tsv, a line a Form, with the election and the constituency from its name.

    python -m ecform20.acs [task folder, default flow/form20/build_doc_]    # JOBS=n: processes (default: all cores)

Only govdoc is needed (not docflow's tasks), so it runs where the OCR's packages are not installed.
"""

from __future__ import annotations

import os
import sys
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

from govdoc import GovFile
from govdoc.util.io import read_json

from ecform20.arith import num, row_status, squeeze

COLUMNS = ("file", "election", "unit", "stations", "stations_ok", "candidates", "valid_votes", "votes")


def rows(file: GovFile, ix, b) -> list[list[str]]:
  """A table block's body rows, by column (squeezed), as tasks._rows has them; headers left out."""
  cells: dict[int, dict[int, str]] = {}
  for c in b.table.cells:
    if c.header or c.repeat_of:
      continue
    r, k = map(int, c.id[1:].split("c"))
    cells.setdefault(r, {})[k] = ix.text[(b.id, c.id)][0].replace("\n", " ").strip()
  order = sorted(cells)
  width = max((max(cs) + 1 for cs in cells.values()), default=0)
  texts, _ = squeeze([[cells[r].get(k, "") for k in range(width)] for r in order])
  return texts


def run(v: list) -> tuple[int, int] | None:
  """(the candidates' run length, the valid votes) of a row that adds up: arith.adds_up's second version, kept."""
  for s in range(0, 6):
    for j in range(s + 2, len(v)):
      seg = v[s:j]
      if v[j] and v[j] >= 1 and None not in seg and sum(seg) == v[j]:
        if sum(1 for x in seg if x) >= 2 or len(seg) >= 3:
          return j - s, v[j]
  return None


def figures(path: Path) -> dict:
  file = GovFile.model_validate(read_json(path))
  ix = file.index()
  stations = ok = votes = valid = 0
  runs: Counter = Counter()
  for b in file.blocks:
    if b.table is None:
      continue
    for t in rows(file, ix, b):
      s = row_status(t, version=3)
      if not s.startswith("station"):
        continue
      v = [num(x) if x.strip() else 0 for x in t]
      stations += 1
      got = run(v)
      if s == "station_ok":
        ok += 1
        if got:
          runs[got[0]] += 1
          valid += got[1]
      if got:
        votes += got[1]
  name = path.name.split(".pdf")[0].removesuffix(".govdoc.json.zst")
  parts = name.split(".")
  return {"file": name, "election": parts[1] if len(parts) > 2 else "", "unit": parts[2] if len(parts) > 2 else "",
          "stations": stations, "stations_ok": ok, "candidates": runs.most_common(1)[0][0] if runs else "",
          "valid_votes": valid, "votes": votes}


def _safe(path: Path):
  try:
    return figures(path)
  except Exception as err:
    return f"{type(err).__name__}: {err}"


def main(argv: list[str] | None = None) -> int:
  argv = sys.argv[1:] if argv is None else argv
  if argv:
    task = Path(argv[0])
  else:
    from ecform20.state import find_root
    task = find_root() / "flow" / "form20" / "build_doc_"
  files = sorted((task / "output").glob("*.govdoc.json.zst"))
  if not files:
    print(f"no GovDoc files in {task / 'output'}", file=sys.stderr)
    return 2
  lines = ["\t".join(COLUMNS)]
  workers = int(os.environ.get("JOBS", os.cpu_count() or 2))
  with ProcessPoolExecutor(max_workers=workers) as pool:  # each file on its own: a few minutes on 4 cores or more
    for i, (path, f) in enumerate(zip(files, pool.map(_safe, files, chunksize=8)), 1):
      if isinstance(f, str):  # one unreadable file is reported, not the end of the table
        print(f"{path.name}: {f}", file=sys.stderr)
        continue
      lines.append("\t".join(str(f[c]) for c in COLUMNS))
      if i % 200 == 0:
        print(f"{i} of {len(files)}", file=sys.stderr)
  (task / "review").mkdir(exist_ok=True)
  out = task / "review" / "f20_acs.tsv"
  out.write_text("\n".join(lines) + "\n", encoding="utf-8")
  print(f"{len(lines) - 1} Forms: {out}")
  return 0


if __name__ == "__main__":
  sys.exit(main())
