"""build_doc_'s arithmetic, added up: from each GovDoc file's `f20:rows_checked` and its `page_kind` tags, a table by
election (review/f20_rows.md, printed too) and a line a file (logs/f20_rows.tsv), so a run can be set against the table
bake-off's score (poc/compare_tables/scores.md: the text layer, 98% of station rows on born-digital pages).

    python -m ecform20.report [task folder, default flow/form20/build_doc_]
"""

from __future__ import annotations

import sys
from collections import Counter, defaultdict
from pathlib import Path

from govdoc.util.io import read_json

COUNTS = ("tables", "station_rows", "station_ok", "total_rows", "total_ok", "columns", "columns_ok")
KINDS = ("votes", "summary", "cover", "repeat", "blank", "unread")


def pct(a: float, b: float) -> str:
  return f"{a / b:.1%}" if b else "–"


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
  by: dict[str, Counter] = defaultdict(Counter)
  rows = ["file\telection\tpages\t" + "\t".join(COUNTS) + "\t" + "\t".join(KINDS) + "\trow_sum\tcolumn_sum"]
  for path in files:
    d = read_json(path)
    name = path.name.split(".pdf")[0].removesuffix(".govdoc.json.zst")
    election = name.split(".")[1] if name.count(".") >= 2 else "?"
    checked = next((i["details"] for i in d.get("issues", []) if i["code"] == "f20:rows_checked"), None)
    kinds = Counter(t["value"] for t in d.get("tags", []) if t["name"] == "page_kind")
    codes = Counter(i["code"] for i in d.get("issues", []))
    c = by[election]
    c["files"] += 1
    c["pages"] += len(d.get("pages", []))
    c["no_check"] += checked is None
    c["no_station"] += bool(checked) and checked["station_rows"] == 0
    for k in COUNTS:
      c[k] += (checked or {}).get(k, 0)
    for k in KINDS:
      c[k] += kinds[k]
    rows.append("\t".join([name, election, str(len(d.get("pages", [])))] + [str((checked or {}).get(k, "")) for k in COUNTS]
                          + [str(kinds[k]) for k in KINDS] + [str(codes["f20:row_sum"]), str(codes["f20:column_sum"])]))
  total = Counter()
  for c in by.values():
    total.update(c)
  lines = ["# build_doc_: the Forms' arithmetic", "",
           "Station rows that add up (candidates, with NOTA or not, to the valid votes), and total columns that are the "
           "sum of the station rows, as `f20_check` counts them (ecform20/arith.py, the bake-off's rules). Pages by "
           "`page_kind`; `unread`: no text layer, left to OCR.", "",
           "| Election | Files | Pages | votes | summary | cover/repeat/blank | unread | Station rows | Rows that add up "
           "| Columns that add up | Files with no station row |",
           "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|"]
  for election, c in [*sorted(by.items()), ("**all**", total)]:
    lines.append(f"| {election} | {c['files']} | {c['pages']} | {c['votes']} | {c['summary']} | "
                 f"{c['cover'] + c['repeat'] + c['blank']} | {c['unread']} | {c['station_rows']} | "
                 f"{pct(c['station_ok'], c['station_rows'])} | {pct(c['columns_ok'], c['columns'])} | "
                 f"{c['no_station'] + c['no_check']} |")
  (task / "review").mkdir(exist_ok=True)
  (task / "logs").mkdir(exist_ok=True)
  (task / "review" / "f20_rows.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
  (task / "logs" / "f20_rows.tsv").write_text("\n".join(rows) + "\n", encoding="utf-8")
  print("\n".join(lines))
  print(f"\na line a file: {task / 'logs' / 'f20_rows.tsv'}")
  return 0


if __name__ == "__main__":
  sys.exit(main())
