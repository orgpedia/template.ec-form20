"""``ecform20 list`` (make list_all): import/pdfs.txt, the Forms to work on, `<state>/form20/<election>/<key>` a line
(the template's spec §E6).

The Forms are the state's sources on the dataset: its hfinfos (``success``), or with ``--downloaded`` those downloaded
here (downloadinfos), with their measurements (pdfinfos) for the kind of their pages: `digital` with no large image on
any page, `scan` and `scan+ocr` (a scan with the scanner's text under it) with large images on most pages, else
`mixed`, as the table bake-off counted them (mahform20_old poc/compare_tables).

    ecform20 list                                  every Form of 2014 and after
    ecform20 list --kind digital --since 2019      the born-digital ones of 2019 and after
    ecform20 list --election ge-2024               one election's
    ecform20 list --keys <file>                    the keys a file names (a sample)
"""

from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from pathlib import Path

from ecform20.state import election_of, election_year, load_state

KINDS = ("digital", "scan", "scan+ocr", "mixed")


def infos(root: Path, state: str, kind: str, form: str = "form20") -> dict[str, dict]:
  out = {}
  for path in sorted((root / "import" / "infos" / state / form).glob(f"*/{kind}.jsonl")):
    for line in path.read_text(encoding="utf-8").splitlines():
      if line.strip():
        row = json.loads(line)
        out[row["record_key"]] = row
  return out


def page_kind(p: dict) -> str:
  n, big = p["page_count"], p["pages_with_large_images"]
  if big == 0:
    return "digital"
  if big >= 0.8 * n:
    return "scan+ocr" if p["word_count"] / max(n, 1) > 150 else "scan"
  return "mixed"


def choose(st, kind: str = "all", since: int = 2014, elections: list[str] | None = None, downloaded: bool = False,
           keys: list[str] | None = None) -> tuple[list[str], Counter]:
  """The lines of import/pdfs.txt, sorted, and their count by (election, kind)."""
  have = infos(st.root, st.code, "downloadinfos" if downloaded else "hfinfos")
  pdfs = infos(st.root, st.code, "pdfinfos")
  wanted = keys if keys is not None else sorted(have)
  lines, kinds = [], Counter()
  for k in wanted:
    if have.get(k, {}).get("status") != "success":
      continue
    e = election_of(k)
    if keys is None and (election_year(e) < since or (elections and e not in elections)):
      continue
    p = pdfs.get(k)
    pk = page_kind(p) if p and p.get("status") == "success" else "unmeasured"
    if kind != "all" and pk != kind:
      continue
    lines.append(f"{st.code}/form20/{e}/{k}")
    kinds[(e, pk)] += 1
  return sorted(lines), kinds


def main(argv: list[str] | None = None) -> int:
  a = argparse.ArgumentParser(prog="ecform20 list", description=__doc__.splitlines()[0])
  a.add_argument("--kind", choices=(*KINDS, "all"), default="all")
  a.add_argument("--since", type=int, default=2014, help="elections of this year and after (default 2014)")
  a.add_argument("--election", action="append", help="only this election (repeatable)")
  a.add_argument("--downloaded", action="store_true", help="the sources downloaded here, not those on the dataset")
  a.add_argument("--keys", type=Path, help="a file of record keys, a line each: only those")
  a.add_argument("--out", type=Path)
  o = a.parse_args(argv)
  st = load_state()
  keys = None
  if o.keys:
    keys = [x.split("#", 1)[0].strip().rsplit("/", 1)[-1] for x in o.keys.read_text().splitlines()]
    keys = [k for k in keys if k]
  lines, kinds = choose(st, o.kind, o.since, o.election, o.downloaded, keys)
  out = o.out or st.root / "import" / "pdfs.txt"
  out.parent.mkdir(parents=True, exist_ok=True)
  head = f"# {len(lines)} Forms: ecform20 list {' '.join(argv if argv is not None else sys.argv[1:])}\n"
  out.write_text(head + "".join(f"{x}\n" for x in lines), encoding="utf-8")
  for (election, kind), n in sorted(kinds.items()):
    print(f"{election}\t{kind}\t{n}")
  print(f"list: {len(lines)} Forms in {out}")
  return 0


if __name__ == "__main__":
  sys.exit(main())
