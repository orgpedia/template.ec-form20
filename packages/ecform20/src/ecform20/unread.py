"""``ecform20 unread``: the state's Form 20 PDFs not read yet, one a line, for the run scripts (spec.md §E7.4;
scripts/run/lists.sh writes every state's into the plan's lists).

  <state> TAB <key> TAB <pages> TAB <the PDF's place, from the folder that holds the repositories' folder>

Not read: in import/pdfs/ and with no status record, or one `waiting`. Left out: the same bytes as a Form already
taken in or listed before it (they are read once), and a PDF that does not open. A `failed` Form is not listed: its
cause is not the OCR.

  --kind scan|text   scan: waiting for OCR, or fewer than 20 words a page, or half its pages or more under a large image
                     (a scan with a scanner's hidden text), by import/infos' pdfinfos: make pdfinfo first; text: the others
  --election ge-2024 [...]   only these;   --problems   what was left out, and why
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

from ecform20.imp.lib.hashes import sha1_b32_file
from ecform20.imp.lib.infos import InfoStore
from ecform20.imp.lib.paths import Paths
from ecform20.state import State, election_of, load_state

WORDS_A_PAGE = 20


def number(key: str) -> list:
  return [int(x) if x.isdigit() else x for x in re.split(r"(\d+)", key)]


def records(st: State) -> dict[str, dict]:
  """key → its status record, of every task of form20."""
  out = {}
  for p in (st.root / "flow" / "form20").glob("*/output/*.status.json"):
    out[p.name[:-len(".pdf.status.json")]] = json.loads(p.read_text(encoding="utf-8"))
  return out


def unread(st: State) -> tuple[list[dict], list[tuple[str, str]]]:
  """([{key, election, pages, kind, path}], [(key, why it is left out)])."""
  store = InfoStore(Paths(st.root, st.code, st.dataset.split("/")[-1], "form20")).load(kinds=("downloadinfos", "pdfinfos"))
  recs = records(st)
  had = {(r.get("source") or {}).get("sha1"): k for k, r in recs.items()}
  rows, out = [], []
  for p in sorted((st.imported / st.sources_rel()).glob("*/*.pdf"), key=lambda p: (p.parent.name, number(p.stem))):
    key, r = p.stem, recs.get(p.stem)
    if r and r.get("status") != "waiting":
      if r.get("status") == "failed":
        out.append((key, "failed in the flow"))
      continue
    info = store.get("pdfinfos", key) or {}
    if not r:
      if info.get("status") == "failed":
        out.append((key, f"does not open: {info.get('error')}"))
        continue
      sha = (store.get("downloadinfos", key) or {}).get("sha1") or sha1_b32_file(p)
      if sha in had:
        out.append((key, f"the same bytes as {had[sha]}"))
        continue
      had[sha] = key
    pages = info.get("page_count") or (r or {}).get("pages") or 0
    scan = bool(r) or (info.get("word_count") or 0) < WORDS_A_PAGE * max(pages, 1) \
      or 2 * (info.get("pages_with_large_images") or 0) >= max(pages, 1)
    rows.append({"key": key, "election": election_of(key), "pages": pages, "kind": "scan" if scan else "text", "path": p})
  return rows, out


def main(argv: list[str] | None = None) -> int:
  ap = argparse.ArgumentParser(prog="ecform20 unread")
  ap.add_argument("--kind", choices=("scan", "text"))
  ap.add_argument("--election", nargs="*", default=[])
  ap.add_argument("--problems", action="store_true")
  a = ap.parse_args(argv)
  st = load_state()
  rows, out = unread(st)
  if a.problems:
    for k, why in out:
      print(f"{k}\t{why}")
    return 0
  base = st.root.parent.parent
  for r in rows:
    if (not a.kind or r["kind"] == a.kind) and (not a.election or r["election"] in a.election):
      print(f"{st.code}\t{r['key']}\t{r['pages']}\t{Path(r['path']).relative_to(base)}")
  print(f"{st.code}: {len(rows)} not read, {len(out)} left out (--problems)", file=sys.stderr)
  return 0
