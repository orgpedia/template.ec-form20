"""Review lists for Studio (studio.md §R3.1), from build_doc_'s status records: which Forms read cleanly, which have
rows or totals that do not add up, which have pages with no text (left to OCR), which have no vote table; and a
sample across the elections to look at. Each list is review/<name>.docs, a Form a line (its document id, and where
it opens: the first row that does not add up, where there is one).

    python -m ecform20.sample [--per 3] [--seed 20]        from flow/form20/build_doc_, after make flow
    make review                                              then, in Studio: #/<state>-form20/~list/sample.docs

Lists:  sample.docs (per election: `per` clean, 2 with rows that do not add up, 1 with unread pages, 1 with no vote
table, where there are such), rows.docs, unread.docs, no_table.docs (every such Form).
"""

from __future__ import annotations

import argparse
import json
import random
import sys
from collections import defaultdict
from pathlib import Path

ARITH = ("f20:row_sum", "f20:column_sum")


def kind(codes: dict) -> str:
  if "f20:no_vote_table" in codes:
    return "no_table"
  if any(c in codes for c in ARITH):
    return "rows"
  if "core:text_left" in codes or "core:text_unread" in codes:
    return "unread"
  return "clean"


def first_bad_row(task: Path, name: str) -> str:
  """The first line of the first row that does not add up, for Studio to open at ("" if none found)."""
  from govdoc import read_json
  p = task / "output" / f"{name}.govdoc.json.zst"
  if not p.exists():
    return ""
  d = read_json(p)
  issue = next((i for i in d.get("issues", []) if i["code"] in ARITH), None)
  if issue is None:
    return ""
  cells = set((issue.get("details") or {}).get("cells") or [(issue.get("details") or {}).get("cell")])
  block = next((b for b in d.get("blocks", []) if b["id"] == issue.get("target")), None)
  for c in (block or {}).get("table", {}).get("cells", []):
    if c["id"] in cells and c.get("lines"):
      return c["lines"][0]
  return ""


def main(argv: list[str] | None = None) -> int:
  a = argparse.ArgumentParser(description=__doc__.splitlines()[0])
  a.add_argument("--per", type=int, default=3, help="clean Forms per election in the sample")
  a.add_argument("--seed", type=int, default=20)
  o = a.parse_args(argv)
  task = Path.cwd()
  from ecform20.state import load_state
  prefix = load_state().id_prefix  # the split step's id_prefix (state.yml, src/flow.yml)
  forms: dict[str, list[tuple[str, str, int]]] = defaultdict(list)  # kind -> (election, name, pages)
  by_election: dict[tuple[str, str], list[tuple[str, str]]] = defaultdict(list)
  for p in sorted((task / "output").glob("*.status.json")):
    r = json.loads(p.read_text(encoding="utf-8"))
    if not r.get("file_id") or r.get("status") == "skipped":
      continue
    codes = ((r.get("issues") or {}).get("by_code") or {})
    name = r["name"]
    election = name.split(".")[1] if name.count(".") >= 2 else "?"
    k = kind(codes)
    forms[k].append((election, name, r.get("pages") or 0))
    by_election[(election, k)].append((prefix + r["file_id"].removeprefix("f_"), name))
  rnd = random.Random(o.seed)
  (task / "review").mkdir(exist_ok=True)

  def line(doc: str, name: str, k: str) -> str:
    item = first_bad_row(task, name) if k == "rows" else ""
    return f"{doc}\t{item}" if item else doc

  sample = []
  elections = sorted({e for e, _ in by_election})
  for e in elections:
    for k, n in (("clean", o.per), ("rows", 2), ("unread", 1), ("no_table", 1)):
      pool = sorted(by_election.get((e, k), []))
      for doc, name in rnd.sample(pool, min(n, len(pool))):
        sample.append(line(doc, name, k))
  (task / "review" / "sample.docs").write_text("\n".join(sample) + "\n", encoding="utf-8")
  for k in ("rows", "unread", "no_table"):
    rows = [line(doc, name, k) for e in elections for doc, name in sorted(by_election.get((e, k), []))]
    (task / "review" / f"{k}.docs").write_text("\n".join(rows) + ("\n" if rows else ""), encoding="utf-8")
  print("election   clean  rows  unread  no_table")
  for e in elections:
    print(f"{e:9s} " + " ".join(f"{len(by_election.get((e, k), [])):6d}" for k in ("clean", "rows", "unread", "no_table")))
  print(f"review/sample.docs: {len(sample)} Forms; review/rows.docs {len(forms['rows'])}, unread.docs "
        f"{len(forms['unread'])}, no_table.docs {len(forms['no_table'])}")
  return 0


if __name__ == "__main__":
  sys.exit(main())
