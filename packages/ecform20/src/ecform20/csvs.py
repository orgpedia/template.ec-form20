"""``ecform20 csv`` (make csv): the votes as CSV files, csv/ at the repository's top, committed in git and served from GitHub (the
template's spec §E7.10). The elections from 2014 on, made from build_doc_'s GovDoc files; no PDF is read again.

  csv/index.csv                              a line an election: Forms, stations, how many are verified
  csv/<election>/summary.csv                 a line a constituency: stations, the checks, the source's URL
  csv/<election>/<state>.<election>.<unit>.csv   a constituency: a line a polling station, a column a candidate
  csv/<election>/<state>.<election>.votes.csv.gz   the whole election: a line a station and candidate

`check` is the constituency's, all its stations together against the Election Commission's machine votes (orgpedia/ec-stats): `pass`; `near`, all candidates
together within 1%; `fail`; `cannot`, with why in summary.csv. A failing constituency is written too, and says so on every line.
`adds_up` is the station's own: its candidates add up to the printed total (empty where the Form prints none). A candidate's name and party are the Commission's
where the votes tell which candidate a column is, else the name printed on the Form, else candidate_<n>.

    ecform20 csv [ge-2024 ...] [--stats ec-stats/export/elections] [--force]        JOBS=n: processes (default: all cores)

An election is made again only when one of its GovDoc files, or this program, is newer than its summary.csv. A Form still
waiting for OCR is left out.
"""

from __future__ import annotations

import argparse
import csv
import gzip
import io
import json
import os
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

from ecform20 import booths
from ecform20.checks import SINCE, each, official, year_of
from ecform20.state import find_root

GOVDOC = ".pdf.govdoc.json.zst"
SUMMARY = ("file", "unit", "constituency", "stations", "valid_votes", "check", "why", "stations_adding_up", "stations_unread",
           "our_votes", "official_votes", "source", "source_url")
INDEX = ("election", "constituencies", "stations", "pass", "near", "fail", "cannot", "stations_verified")


def stats_folder(root: Path, given: str | None) -> Path:
  if given or os.environ.get("EC_STATS"):
    return Path(given or os.environ["EC_STATS"])
  return next((p / "ec-stats/export/elections" for p in root.parents if (p / "ec-stats/export").is_dir()),
              Path("ec-stats/export/elections"))


def figures_of(stats: Path, state: str) -> dict:
  off = official(stats, state)
  if state == "tg":  # in 2014 Telangana's constituencies were Andhra Pradesh's
    off.update({k: v for k, v in official(stats, "ap").items() if k[0].endswith("-2014")})
  return off


def headings(f: dict) -> list[tuple[int, str, str]]:
  """(the column, the candidate, the party) of each candidate; a column of nothing that is nobody's left out."""
  table = f.get("table") or []
  out, seen = [], Counter()
  for k, total in enumerate(f["sums"]):
    x = table[k] if k < len(table) else {}
    name = " ".join((x.get("name") or (f["names"][k] if k < len(f["names"]) else "") or "").split())
    known = x.get("eci") is not None
    if not total and not known:
      continue
    name = name or f"candidate_{len(out) + 1}"
    seen[name] += 1
    out.append((k, name if seen[name] == 1 else f"{name} ({seen[name]})", (x.get("party") or "") if known else ""))
  return out


def write(path: Path, rows: list[list]) -> None:
  buf = io.StringIO()
  csv.writer(buf, lineterminator="\n").writerows(rows)
  data = buf.getvalue()
  if not path.exists() or path.read_text(encoding="utf-8") != data:
    path.write_text(data, encoding="utf-8")


def election(root: Path, state: str, code: str, files: list[Path], off: dict, out: Path, old: Path | None) -> dict:
  """One election's files; its line of index.csv."""
  source = "form20"
  if state == "jh" and code == booths.ELECTION and old:
    forms, source = booths.web_pages(old, state, off), "ceo web page"
  elif state == "jk" and code == booths.ELECTION and old:
    forms, source = booths.spreadsheets(old, state), "ceo spreadsheet"
  else:
    forms = []
    for f in each(booths._read, files):
      if isinstance(f, dict):
        forms.append(f)
      else:
        print(f"  not read: {f}", file=sys.stderr)
  rounds = [f for f in forms if f["by_round"]]
  forms = booths.settled(forms, off, code, root / "import" / "pdfs" / state / "form20" / code) if forms else []
  urls = {}
  infos = root / "import" / "infos" / state / "form20" / code / "urlinfos.jsonl"
  for line in infos.read_text(encoding="utf-8").splitlines() if infos.exists() else []:
    r = json.loads(line)
    urls[r["record_key"]] = r.get("source_url") or ""
  folder = out / code
  folder.mkdir(parents=True, exist_ok=True)
  lines, long, made, count = [], [["constituency_no", "constituency", "row", "station", "candidate", "party", "votes", "check"]], set(), Counter()
  for f in sorted(forms, key=lambda f: [int(x) if x.isdigit() else x for x in re.split(r"(\d+)", f["unit"])]):
    g = booths.grade(f)
    key = f"{state}.{code}.{f['unit']}"
    rows = [r for r in f["station_rows"] if len(r[2]) == f["candidates"]] if f["candidates"] else []
    count["constituencies"] += 1
    count["stations"] += len(rows)
    count[g] += 1
    count["stations_verified"] += len(rows) if g in ("pass", "near") else 0
    unit = m.group(1) if (m := re.fullmatch(r"ac(\d+)(?:-\d+)?", f["unit"])) else ""
    good = sum(sum(r[2]) == r[3] for r in rows)
    lines.append([f"{key}.csv" if rows else "", f["unit"], f["name"], len(rows), sum(sum(r[2]) for r in rows), g,
                  (f["official_why"] if g == "cannot" else f["cause"] if g != "pass" else ""), good, f["stations_unread"],
                  f["ours"], f["eci"], source, urls.get(f["file"], "")])
    if not rows:
      continue
    heads = headings(f)
    table = [["row", "station", "station_as_printed", "page"] + [f"{n} ({p})" if p else n for _, n, p in heads]
             + ["valid_votes", "adds_up", "check"]]
    for i, r in enumerate(rows, 1):
      printed = " | ".join(" ".join(x.split()) for x in r[0] if x.strip())
      n = next((v for x in r[0] if (v := booths.number(x, int(unit or 0)))), None)
      station = f"{n[0]}{n[1]}" if n else ""
      table.append([i, station, printed, r[1] or ""] + [r[2][k] for k, _, _ in heads] + ([sum(r[2]), "", g] if r[3] is None else [r[3], int(sum(r[2]) == r[3]), g]))
      long += [[unit or f["unit"], f["name"], i, station, n_, p, r[2][k], g] for k, n_, p in heads]
    write(folder / f"{key}.csv", table)
    made.add(f"{key}.csv")
  for f in rounds:
    lines.append(["", f["unit"], f.get("name", ""), 0, "", "cannot", "by_round", "", "", "", "", source, urls.get(f["file"], "")])
    count["constituencies"] += 1
    count["cannot"] += 1
  gz = folder / f"{state}.{code}.votes.csv.gz"
  buf = io.StringIO()
  csv.writer(buf, lineterminator="\n").writerows(long)
  with open(gz, "wb") as raw, gzip.GzipFile(filename="", mode="wb", fileobj=raw, mtime=0) as z:  # the same bytes for the same votes
    z.write(buf.getvalue().encode("utf-8"))
  for p in folder.glob(f"{state}.{code}.*.csv"):  # a constituency no Form gives now
    if p.name not in made:
      p.unlink()
  write(folder / "summary.csv", [list(SUMMARY)] + lines)
  return {"election": code, **count}


def main(argv: list[str] | None = None) -> int:
  ap = argparse.ArgumentParser(prog="ecform20 csv", description="the votes as CSV files, csv/")
  ap.add_argument("elections", nargs="*", help=f"these only (default: every one from {SINCE} on with a Form read)")
  ap.add_argument("--stats", help="ec-stats' export/elections (default: $EC_STATS, or ec-stats/ in a folder above)")
  ap.add_argument("--force", action="store_true", help="make every election again")
  a = ap.parse_args(sys.argv[1:] if argv is None else argv)
  root = find_root()
  state = root.name.removesuffix("-form20") if not (root / "state.yml").exists() else \
    re.search(r"^code: *(\w+)", (root / "state.yml").read_text(encoding="utf-8"), re.M).group(1)
  out, outputs = root / "csv", root / "flow" / "form20" / "build_doc_" / "output"
  by: dict[str, list[Path]] = defaultdict(list)
  for p in sorted(outputs.glob(f"*{GOVDOC}")):
    if year_of(p.name) < SINCE and p.name.split(".")[1] not in a.elections:  # an older one only when it is named
      continue
    st = p.with_name(p.name.removesuffix(".govdoc.json.zst") + ".status.json")
    if st.exists() and json.loads(st.read_text(encoding="utf-8")).get("status") != "done":
      continue
    by[p.name.split(".")[1]].append(p)
  old = booths.not_pdfs(root, state)
  if old:
    by.setdefault(booths.ELECTION, [])
  want = a.elections or sorted(by)
  index = {}
  if (out / "index.csv").exists():
    index = {r["election"]: r for r in csv.DictReader((out / "index.csv").open(encoding="utf-8"))}
  off = None
  for code in want:
    if code not in by:
      print(f"{state} {code}: nothing read")
      continue
    done = out / code / "summary.csv"
    newest = max([p.stat().st_mtime for p in by[code]] + [Path(m).stat().st_mtime for m in (__file__, booths.__file__)])
    stamp = root / "flow" / "form20" / "build_doc_" / "logs" / "csv" / code
    if not a.force and done.exists() and code in index and stamp.exists() and stamp.stat().st_mtime >= newest:
      continue
    if off is None:
      off = figures_of(stats_folder(root, a.stats), state)
    line = election(root, state, code, by[code], {k: v for k, v in off.items() if k[0] == code}, out, old)
    index[code] = line
    write(out / "index.csv", [list(INDEX)] + [[index[e].get(c) or 0 if c != "election" else e for c in INDEX] for e in sorted(index)])
    stamp.parent.mkdir(parents=True, exist_ok=True)
    stamp.touch()
    print(f"{state} {code}: {line.get('constituencies', 0)} constituencies, {line.get('stations', 0):,} stations, "
          f"{line.get('stations_verified', 0):,} verified", flush=True)
  if index:
    write_readme(out, state, index)
    write_table(root / "README.md", index)
  return 0


START, END = "<!-- csv:start -->", "<!-- csv:end -->"


def write_table(path: Path, index: dict) -> None:
  """The repository's README: what csv/ has, an election a line, between its two marks (put before ## Status the first time)."""
  if not path.exists():
    return
  names = {"ge": "Lok Sabha", "ae": "Assembly", "gb": "Lok Sabha by-elections", "ab": "Assembly by-elections"}
  rows = "\n".join(f"| [{names.get(e[:2], e[:2])} {e[3:]}](csv/{e}/summary.csv) | {int(r.get('constituencies') or 0):,} | {int(r.get('stations') or 0):,} "
                   f"| {int(r.get('stations_verified') or 0):,} |" for e, r in sorted(index.items(), key=lambda x: (x[0][3:], x[0])))
  text = f"""{START}
## The votes, as CSV

`csv/<election>/` has a file a constituency: a line a polling station, a column a candidate. Every line says whether the constituency's
votes agree with the Election Commission's (`check`: `pass`, `near` within 1%, `fail`, `cannot`). [csv/README.md](csv/README.md) has the columns.

| Election | Constituencies | Polling stations | Verified (pass or near) |
|---|---:|---:|---:|
{rows}

{END}"""
  s = path.read_text(encoding="utf-8")
  if START in s and END in s:
    n = s[:s.index(START)] + text + s[s.index(END) + len(END):]
  else:
    n = s.replace("## Status", text + "\n\n## Status", 1) if "## Status" in s else s.rstrip("\n") + "\n\n" + text + "\n"
  if n != s:
    path.write_text(n, encoding="utf-8")


def write_readme(out: Path, state: str, index: dict) -> None:
  doc = __doc__.split("\n\n")
  text = f"""# {state}: booth-wise votes as CSV

Every candidate's votes at every polling station, read from the Form 20s (the final result sheets) of the elections from {SINCE} on.
Made by `ecform20 csv`; do not edit by hand.

{chr(10).join(x for x in doc[1].splitlines()).replace("  csv/", "    csv/")}

{doc[2]}

Read by machine, many of them from scans, and not proofread: use `check` and `adds_up`. The official figures are the Election Commission's.
"""
  if not (out / "README.md").exists() or (out / "README.md").read_text(encoding="utf-8") != text:
    (out / "README.md").write_text(text, encoding="utf-8")


if __name__ == "__main__":
  sys.exit(main())
