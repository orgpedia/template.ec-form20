"""Lok Sabha 2014, booth by booth: every candidate's votes at every polling station we have read, checked against the
Election Commission's figures (checks.py), with the station's place on the map.

  votes from     build_doc_'s GovDoc files (<state>-form20), Jharkhand's web pages and Jammu & Kashmir's spreadsheets
                 (their import/html and import/xls), and Uttar Pradesh from Raphael Susewind's india-religion-politics (uploksabha2014.csv)
  places from    Raphael Susewind's mapping-indias-elections (2014), the *.boothraw layers: the Election Commission's
                 own points, by state, assembly constituency and booth number

    python -m ecform20.booths --out ls2014 [--states ka jh] [--root ec-form20] [--places mapping-indias-elections]

Written, a file a state: stations/<state>.csv.gz (a line a station: its numbers as printed, the booth number matched,
its place and name, its valid votes) and votes/<state>.csv.gz (a line a station and candidate); summary.tsv, a line a
constituency: stations, the official check (pass, near: within 1%, fail, cannot, and why), stations placed.
"""

from __future__ import annotations

import argparse
import csv
import gzip
import os
import re
import struct
import sys
from collections import Counter, defaultdict
from difflib import SequenceMatcher
from html.parser import HTMLParser
from pathlib import Path
from statistics import median

from govdoc import GovFile
from govdoc.util.io import read_json

from ecform20.arith import DEVA, num
from ecform20.checks import Row, checked, each, figures, numbering, official, read_form, serial, split

ELECTION = "ge-2014"
PLACES = {"an": "andamannicobarislands", "ap": "andhrapradesh", "ar": "arunachalpradesh", "as": "assam", "br": "bihar",
          "cg": "chhattisgarh", "ch": "chandigarh", "dl": "delhi", "ga": "goa", "gj": "gujarat", "hp": "himachalpradesh",
          "hr": "haryana", "jh": "jharkhand", "jk": "jammukashmir", "ka": "karnataka", "kl": "kerala",
          "ld": "lakshadweep", "mh": "maharashtra", "ml": "meghalaya", "mn": "manipur", "mp": "madhyapradesh",
          "mz": "mizoram", "nl": "nagaland", "od": "orissa", "pb": "punjab", "py": "puducherry", "rj": "rajasthan",
          "sk": "sikkim", "tg": "andhrapradesh", "tn": "tamilnadu", "tr": "tripura", "uk": "uttarakhand",
          "up": "uttarpradesh", "wb": "westbengal"}
STATS = {"tg": "ap"}  # in 2014 Telangana's constituencies were Andhra Pradesh's


# ------------------------------------------------------------------------------------------- the places
def dbf(path: Path):
  with open(path, "rb") as f:
    h = f.read(32)
    n, head, size = struct.unpack("<IHH", h[4:12])
    fields = []
    while (b := f.read(32))[:1] != b"\r" and len(b) == 32:
      fields.append((b[:11].split(b"\0")[0].decode(), b[16]))
    f.seek(head)
    for _ in range(n):
      r, at, d = f.read(size), 1, {}
      for name, length in fields:
        d[name] = r[at:at + length].decode("utf-8", "replace").strip()
        at += length
      yield d


def points(path: Path):
  with open(path, "rb") as f:
    f.seek(100)
    while len(h := f.read(8)) == 8:
      body = f.read(struct.unpack(">i", h[4:])[0] * 2)
      yield struct.unpack("<dd", body[4:20]) if struct.unpack("<i", body[:4])[0] == 1 else (None, None)


def places(folder: Path, state: str) -> dict[int, dict[int, dict]]:
  """{constituency: {booth number: {name, lat, lon, pc, ok}}}; `ok`: the point is kept in the cleaned layer (inside its
  district). A number given twice keeps its first point, marked `twice`."""
  name = PLACES[state]
  raw, clean = folder / name / f"{name}.boothraw", folder / name / f"{name}.booth"
  if not raw.with_suffix(".boothraw.dbf").exists() and not Path(f"{raw}.dbf").exists():
    return {}
  kept = Counter((d["ac"], d["booth"], d["booth_name"]) for d in dbf(Path(f"{clean}.dbf")))
  out: dict[int, dict[int, dict]] = defaultdict(dict)
  for d, (lon, lat) in zip(dbf(Path(f"{raw}.dbf")), points(Path(f"{raw}.shp"))):
    if not d["ac"].isdigit() or not d["booth"].isdigit():
      continue
    at = out[int(d["ac"])]
    if int(d["booth"]) in at:
      at[int(d["booth"])]["twice"] = True
      continue
    at[int(d["booth"])] = {"name": d["booth_name"], "lat": lat, "lon": lon, "pc": d["pc"], "ac_name": d["ac_name"],
                           "ok": kept[(d["ac"], d["booth"], d["booth_name"])] > 0, "twice": False}
  return out


# ------------------------------------------------------------------------------------------- a station's number
def number(cell: str, ac: int) -> tuple[int, str] | None:
  """(the booth's number, the letter of an auxiliary one) in a cell: 24, 169(A), 103 A, 46/24, 45001 (45, 001), 12-Name."""
  s = cell.translate(DEVA).strip()
  s = re.sub(r"\.0$", "", s)
  if m := re.match(rf"^0*{ac}\s*[/\-.]\s*(\d{{1,3}})\s*[-(]?\s*([A-Za-z]?)\)?(?![\w])", s):
    return int(m.group(1)), m.group(2).upper()
  if m := re.match(rf"^{ac}(\d{{3}})\s*([A-Za-z]?)$", s):
    return int(m.group(1)), m.group(2).upper()
  if m := re.match(r"^(\d{1,3})\s*[-/(]?\s*([A-Za-zक-ह])?\)?(?=$|[\s\-.,:])", s):
    return int(m.group(1)), (m.group(2) or "").upper()
  return None


def plain(name: str) -> str:
  s = re.sub(r"\b(govt|government|primary|upper|school|middle|high|sec|secondary|senior|room|no|side|part|east|west|north|south|"
             r"left|right|new|old|wing|building)\b", " ", name.lower())
  return re.sub(r"[^a-z]", "", s)


def agree(rows: list, nums: list, at: dict) -> tuple[int, int]:
  """(stations whose printed name is the map's, stations with both names)."""
  same = both = 0
  for r, n in zip(rows, nums):
    p = at.get(n[0]) if n else None
    a, b = plain(" ".join(r[0])), plain(p["name"]) if p else ""
    if len(a) >= 4 and len(b) >= 4:
      both += 1
      same += a in b or b in a or SequenceMatcher(None, a, b).ratio() > 0.6
  return same, both


def numbers(rows: list, ac: int, at: dict[int, dict]) -> tuple[int, list]:
  """Which of the cells before the votes is the booth's number: the one whose numbers are most nearly the numbers on the
  map, and whose names are the map's where the Form prints them. (its column, each row's (number, letter) by it)."""
  known = set(at)
  width = max((len(r[0]) for r in rows), default=0)
  best, col, got = -1.0, -1, [None] * len(rows)
  for k in range(width):
    v = [number(r[0][k], ac) if k < len(r[0]) else None for r in rows]
    have = {x[0] for x in v if x}
    if sum(x is not None for x in v) < 0.6 * len(rows) or len(have) < 0.6 * len(rows):
      continue
    score = len(have & known) / max(1, len(have | known)) if known else 0.5
    same, both = agree(rows, v, at)
    if both >= 10:
      score += same / both
    if score > best + 0.002:
      best, col, got = score, k, v
  return col, got


def printed_numbers(path: Path, rows: list, sums: list[int]) -> list:
  """The rows with their booths' numbers taken from the PDF's own text, for a Form whose first columns were left out as
  unreadable (names in an old Hindi font, the number with them: Uttarakhand). A row is the page's line that holds its
  votes in their order; its number what the line starts with (`31 31&...`: the second)."""
  import pypdfium2 as pdfium
  blank = next((k for k, x in enumerate(sums) if x), 0)  # columns read empty before the first candidate
  lines: dict[int, list[str]] = defaultdict(list)
  pdf = pdfium.PdfDocument(path)
  for n in {r[1] for r in rows if r[1]}:
    lines[n] = pdf[n - 1].get_textpage().get_text_range().splitlines()
  start = re.compile(r"\s*(?:\d{1,3}\s+(?=\d{1,3}\s*&))?(\d{1,3})(?=[\s&-])\W*(?=\D)")  # a number, then a name
  out, done = [], (0, -1)  # (page, the line of the row before)
  for r in rows:
    tail = " " + " ".join(str(x) for x in r[2][blank:]) + " "
    page = lines.get(r[1], [])
    first = done[1] + 1 if done[0] == r[1] else 0
    for j in range(first, len(page)):
      at = f" {page[j]} ".find(tail)
      if at < 0:
        continue
      done = (r[1], j)
      if m := re.match(r"\s*(\d{1,3})\s*$", page[j][:at]):  # the number alone before the votes
        r = ([m.group(1)], *r[1:])
        break
      # a long name goes over some lines: the number is on the first of them
      for k in range(max(first, j - 5), j + 1):
        if m := start.match(page[j][:at] if k == j else page[k]):
          r = ([m.group(1)], *r[1:])
          break
      break
    out.append(r)
  return out


# ------------------------------------------------------------------------------------------- the other sources
class _Table(HTMLParser):
  def __init__(self):
    super().__init__()
    self.rows, self.cell, self.span = [], None, 1

  def handle_starttag(self, tag, attrs):
    if tag == "tr":
      self.rows.append([])
    elif tag in ("td", "th") and self.rows:
      self.cell, self.span = [], int(re.sub(r"\D", "", dict(attrs).get("colspan") or "1") or 1)

  def handle_endtag(self, tag):
    if tag in ("td", "th") and self.cell is not None:
      self.rows[-1] += [" ".join("".join(self.cell).split())] + [""] * (min(self.span, 60) - 1)
      self.cell = None

  def handle_data(self, data):
    if self.cell is not None:
      self.cell.append(data)


def from_grid(name: str, grid: list[list[str]]) -> dict:
  """A Form's figures from a web page's or a spreadsheet's rows of cells."""
  width = max((len(r) for r in grid), default=0)
  rows, words = [], []
  for i, r in enumerate(grid):
    t = [re.sub(r"^(\d+)\.0$", r"\1", x.strip()) for x in r] + [""] * (width - len(r))
    v = [num(x) for x in t]
    if sum(x is not None for x in v) < 4 or numbering(v):
      if not rows and any(t):
        words.append((i, t))
      continue
    rows += [Row("table", i, 1, x) for x in split(t)]
  return figures(name, rows, {width: words}, keep=True)


def by_columns(f: dict, grid: list[list[str]], off: dict | None) -> dict:
  """A Form whose rows have no total we can use: its candidates' columns found by their sums, taken only when every
  official candidate's votes are, to the vote, the sum of a column. Else the Form as it was."""
  if not off or not off["machine"]:
    return f
  rows = [r for r in grid if number(r[0] if r else "", 0) and sum(num(x) is not None for x in r) >= 4]
  if len(rows) < 20:
    return f
  width = Counter(map(len, rows)).most_common(1)[0][0]
  rows = [r for r in rows if len(r) == width and not numbering([num(x) for x in r])]
  cols = [[num(x) or 0 for x in c] for c in zip(*rows)]
  sums = [sum(c) for c in cols]
  use, taken = [], set()
  for c in off["candidates"]:
    if c["votes"]:
      k = next((k for k in range(1, width) if sums[k] == c["votes"] and k not in taken), None)
      if k is None:
        return f
      taken.add(k)
      use.append(k)
  use.sort()
  n = len(use)
  g = figures(f["file"], [], {})
  g.update(candidates=n, names=[""] * n, sums=[sums[k] for k in use], stations=len(rows), no_total=len(rows),
           station_rows=[(r[:min(use)], None, [num(r[k]) or 0 for k in use], None, 0) for r in rows])
  return g


def not_pdfs(root: Path, state: str) -> Path | None:
  """Lok Sabha 2014's Forms that are not PDFs: Jharkhand's web pages, Jammu and Kashmir's spreadsheets, in import/."""
  kind = {"jh": "html", "jk": "xls"}.get(state)
  folder = root / "import" / kind / state / "form20" / ELECTION if kind else None
  return folder if folder and folder.is_dir() else None


def web_pages(folder: Path, state: str, off: dict) -> list[dict]:
  """A page a constituency, <state>.ge-2014.ac<n>.form20.html."""
  out = []
  pages = {int(m.group(1)): p for p in folder.glob("*.html") if (m := re.search(r"\.ac(\d+)\.form20\.html$", p.name))}
  for ac, p in sorted(pages.items()):
    t = _Table()
    t.feed(p.read_bytes().decode("utf-8", "replace"))
    unit = f"ac{ac}"
    f = from_grid(f"{state}.{ELECTION}.{unit}.form20", t.rows)
    out.append(f if f["candidates"] else by_columns(f, t.rows, off.get((ELECTION, unit))))
  return out


def spreadsheets(folder: Path, state: str) -> list[dict]:
  """A sheet a constituency, its number first in the sheet's name; a constituency in two files: the fuller sheet."""
  import xlrd
  best: dict[int, dict] = {}
  for p in sorted(folder.glob("*.xls")):
    for s in xlrd.open_workbook(p).sheets():
      m = re.match(r"\s*(\d{1,3})\b", s.name)
      if not m:
        continue
      f = from_grid(f"{state}.{ELECTION}.ac{int(m.group(1))}.form20",
                    [[str(x) for x in s.row_values(r)] for r in range(s.nrows)])
      if f["stations_ok"] > best.get(int(m.group(1)), {"stations_ok": 0})["stations_ok"]:
        best[int(m.group(1))] = f
  return [best[k] for k in sorted(best)]


def susewind(path: Path, state: str, off: dict) -> tuple[list[dict], dict]:
  """Uttar Pradesh from uploksabha2014.csv: votes by party (independents together), so the official candidates are put
  together by party for the check. (forms, the official figures so put together)."""
  by: dict[int, list] = defaultdict(list)
  with open(path, encoding="utf-8", newline="") as f:
    rd = csv.DictReader(f)
    cols = [c for c in rd.fieldnames or [] if c.startswith("votes_") and "percent" not in c]
    for r in rd:
      by[int(r["ac_id_09"])].append((r["booth_id_14"], {c: int(float(r[c])) for c in cols if r[c]}, r))
  forms = []
  for ac, rows in sorted(by.items()):
    names = sorted({c for _, v, _ in rows for c in v})
    f = figures(f"{state}.{ELECTION}.ac{ac}.form20", [], {})
    f.update(candidates=len(names), names=[c[6:-3] for c in names], sums=[sum(v.get(c, 0) for _, v, _ in rows) for c in names],
             stations=len(rows), stations_ok=len(rows),
             station_rows=[([b], None, [v.get(c, 0) for c in names], sum(v.values()), 0) for b, v, _ in rows])
    forms.append(f)
  put = {}
  for k, o in off.items():
    if not k[1].startswith("ac"):
      continue
    by_party: dict[str, dict] = {}
    for c in o["candidates"]:
      x = by_party.setdefault(c["party"], {"name": c["name"], "party": c["party"], "votes": 0})
      if x["votes"]:
        x["name"] = f"{c['party']} candidates"
      x["votes"] += c["votes"]
    put[k] = {**o, "candidates": list(by_party.values())}
  return forms, put


# ------------------------------------------------------------------------------------------- a whole seat's file
def distance(sums: list[int], votes: list[int]) -> float:
  """How far two lists of votes are, whatever their order: the differences, as a share of the official votes."""
  a, b = sorted(sums, reverse=True), sorted(votes, reverse=True)
  n = max(len(a), len(b))
  a, b = a + [0] * (n - len(a)), b + [0] * (n - len(b))
  return sum(abs(x - y) for x, y in zip(a, b)) / max(1, sum(b))


def constituencies(f: dict, off: dict) -> list[dict]:
  """A file of a whole Lok Sabha seat (or of several) taken apart into its assembly constituencies: the stations cut
  where the serial numbers start again or a row of totals stands, and a run of pieces taken as a constituency only
  when its votes are, within 1%, one constituency's official ones. What fits none is left as it was."""
  pieces: list[list] = []
  last = None
  for r in f["station_rows"]:
    n = serial(Row("", 0, 0, r[0] or [""]))
    if last is None or r[4] != last[4] or len(r[2]) != len(last[2]) or (n is not None and n <= 2 and last_n and last_n > 5):
      pieces.append([])
    pieces[-1].append(r)
    last, last_n = r, n if n is not None else (last_n if last is not None else None)
  free = {k[1]: [c["votes"] for c in v["candidates"]] for k, v in off.items() if k[1].startswith("ac") and v["machine"]}
  out, rest, i = [], [], 0
  while i < len(pieces):
    best = None
    n = len(pieces[i][0][2])
    sums, rows = [0] * n, []
    for j in range(i, min(i + 12, len(pieces))):
      if len(pieces[j][0][2]) != n:
        break
      rows = rows + pieces[j]
      sums = [a + sum(r[2][k] for r in pieces[j]) for k, a in enumerate(sums)]
      total = sum(sums)
      for u, v in free.items():
        if abs(sum(v) - total) <= 0.03 * total + 5 and (d := distance(sums, v)) <= 0.01 and (best is None or d < best[0]):
          best = (d, u, j, rows, sums)
      if best and best[0] == 0:
        break
    if best is None:
      rest += pieces[i]
      i += 1
      continue
    _, u, j, rows, sums = best
    free.pop(u)
    g = figures(f["file"], [], {})
    g.update(file=f["file"], unit=u, candidates=len(sums), names=[""] * len(sums), sums=sums, stations=len(rows),
             stations_ok=sum(sum(r[2]) == r[3] for r in rows), station_rows=rows, valid_votes=sum(sums))
    g["stations_bad"] = g["stations"] - g["stations_ok"]
    out.append(g)
    i = j + 1
  if not out:
    return [f]
  if rest:
    n = Counter(len(r[2]) for r in rest).most_common(1)[0][0]
    f.update(station_rows=rest, candidates=n, stations=len(rest), names=[""] * n,
             sums=[sum(r[2][k] for r in rest if len(r[2]) == n) for k in range(n)], print=None, post=None)
    out.append(f)
  return out


def by_lines(file: GovFile) -> list[list[str]]:
  """The Form's printed lines, a cell a word: for a table with no rules, whose every cell has a number."""
  out = []
  for page in file.pages:
    words = [w for w in page.words or [] if w.bbox]
    if not words:
      continue
    near = 0.5 * median(w.bbox[3] - w.bbox[1] for w in words)
    lines: list[tuple[float, list]] = []
    for w in sorted(words, key=lambda w: w.bbox[1] + w.bbox[3]):
      mid = (w.bbox[1] + w.bbox[3]) / 2
      if lines and mid - lines[-1][0] <= near:
        lines[-1][1].append(w)
      else:
        lines.append((mid, [w]))
    out += [[w.text for w in sorted(ws, key=lambda w: w.bbox[0])] for _, ws in lines]
  return out


def _read(path: Path):
  try:
    f = read_form(path, keep=True)
    if f["stations_ok"] < 20 and not f["by_round"]:  # no table, or none that adds up: its lines, if they do better
      grid = [r for r in by_lines(GovFile.model_validate(read_json(path))) if sum(num(x) is not None for x in r) >= 4]
      common = Counter(map(len, grid)).most_common(1)[0][0] if grid else 0
      g = from_grid(f["file"], [r for r in grid if len(r) == common or r[0].lower().startswith("total")])
      if g["stations_ok"] > f["stations_ok"] + 10:
        return g
      f["grid"] = grid if not f["candidates"] else None
    return f
  except Exception as err:
    return f"{path.name}: {type(err).__name__}: {err}"


# ------------------------------------------------------------------------------------------- the build
def grade(f: dict) -> str:
  """pass; near (the sums of all, and of the largest, within 1% of the official); fail; cannot."""
  if f["official"] != "fail":
    return f["official"]
  t = [x for x in f["table"] if x["eci"] is not None]
  if not t or f.get("count_off") and len(t) < 2:
    return "fail"
  off = sum(abs(x["ours"] - x["eci"]) for x in t)
  return "near" if off <= 0.01 * max(1, sum(x["eci"] for x in t)) and f["cause"] not in ("other_constituency",) else "fail"


def settled(forms: list[dict], off: dict, election: str, pdfs: Path) -> list[dict]:
  """An election's Forms as read (`_read`), made ready to write out: checked; a file of several constituencies cut into
  them; a constituency given twice kept once, the better; the booths' numbers from the PDF where the reading left them out."""
  forms = [f for f in forms if not f["by_round"]]
  forms = [by_columns(f, f["grid"], off.get((election, f["unit"]))) if f.get("grid") else f for f in forms]
  for f in forms:  # a spreadsheet's rows below its last station: a 0 or nothing in every cell
    f["station_rows"] = [r for r in f["station_rows"] if sum(r[2]) or any(re.search(r"[1-9A-Za-z]", x) for x in r[0])]
  checked(forms, off)
  apart: list[dict] = []
  for f in forms:
    if f["official"] != "pass" and (f["official_why"] == "not_one_constituency" or f["stations"] > 700
                                    or len({len(r[2]) for r in f["station_rows"]}) > 1 and f["stations"] > 450):
      apart += constituencies(f, off)
    else:
      apart.append(f)
  if len(apart) != len(forms):
    forms = apart
    checked(forms, off)
  copies = Counter(f["unit"] for f in forms)  # a constituency given twice (its own scan, and in its seat's file): the better
  if max(copies.values(), default=0) > 1:
    for f in forms:
      if copies[f["unit"]] > 1:
        checked([f], off)  # each by itself, not the two added up as a constituency's parts are
    rank, once = {"pass": 0, "near": 1, "fail": 2, "cannot": 3}, {}
    for f in sorted(forms, key=lambda f: (rank[grade(f)], -f["stations"])):
      once.setdefault(f["unit"], f)
    forms = checked([f for f in forms if once[f["unit"]] is f], off)
  for f in forms:
    pdf = pdfs / f"{f['file']}.pdf"
    if f["candidates"] and f["station_rows"] and not any(x.strip() for r in f["station_rows"] for x in r[0]) and pdf.exists():
      f["station_rows"] = printed_numbers(pdf, f["station_rows"], f["sums"])
  return forms


def build(state: str, a) -> list[dict]:
  root, out = Path(a.root), Path(a.out)
  files = sorted((root / f"{state}-form20/flow/form20/build_doc_/output").glob(f"{state}.{ELECTION}.*.govdoc.json.zst"))
  off = {k: v for k, v in official(Path(a.stats), STATS.get(state, state)).items() if k[0] == ELECTION}
  old = not_pdfs(root / f"{state}-form20", state)
  source = "form20"
  if state == "jh" and old:
    forms, source = web_pages(old, state, off), "ceo web page"
  elif state == "jk" and old:
    forms, source = spreadsheets(old, state), "ceo spreadsheet"
  elif state == "up" and a.up:
    (forms, off), source = susewind(Path(a.up), state, off), "susewind"
  else:
    forms = [f for f in each(_read, files) if isinstance(f, dict) or print(f, file=sys.stderr)]
  if not forms:
    return []
  forms = settled(forms, off, ELECTION, root / f"{state}-form20/import/pdfs/{state}/form20/{ELECTION}")
  where = places(Path(a.places), state)
  lines = []
  for d in ("stations", "votes"):
    (out / d).mkdir(parents=True, exist_ok=True)
  with gzip.open(out / "stations" / f"{state}.csv.gz", "wt", encoding="utf-8", newline="") as fs, \
       gzip.open(out / "votes" / f"{state}.csv.gz", "wt", encoding="utf-8", newline="") as fv:
    ws, wv = csv.writer(fs), csv.writer(fv)
    ws.writerow(["state", "ac", "ac_name", "station", "printed", "booth", "letter", "lat", "lon", "place", "place_kept",
                 "votes", "page", "check", "source"])
    wv.writerow(["state", "ac", "station", "candidate", "party", "votes"])
    for f in forms:
      m = re.fullmatch(r"ac(\d+)(-\d+)?", f["unit"])
      ac = int(m.group(1)) if m else 0
      at = where.get(ac, {}) if m else {}
      one = m is not None and f["official_why"] != "not_one_constituency"
      rows = f["station_rows"] if f["candidates"] else []
      rows = [r for r in rows if len(r[2]) == f["candidates"]]
      col, nums = numbers(rows, ac, at) if one else (-1, [None] * len(rows))
      g = grade(f)
      placed = Counter()
      for i, (r, n) in enumerate(zip(rows, nums), 1):
        p = at.get(n[0]) if n else None
        placed["placed"] += p is not None
        placed["kept"] += bool(p and p["ok"] and not p["twice"])
        sid = f"{f['unit']}-{i}"
        ws.writerow([state, ac or "", f["name"] or (p or {}).get("ac_name", ""), sid, " | ".join(x for x in r[0] if x.strip()),
                     n[0] if n else "", n[1] if n else "", *(([f"{p['lat']:.6f}", f"{p['lon']:.6f}"] if p["lat"] is not None else ["", ""])
                     + [p["name"], int(p["ok"] and not p["twice"])] if p else ["", "", "", ""]), sum(r[2]), r[1] or "", g, source])
        for x, v in zip(f["table"], r[2]):
          wv.writerow([state, ac or "", sid, x["name"], x["party"], v])
      lines.append({"state": state, "unit": f["unit"], "name": f["name"], "stations": len(rows), "check": g,
                    "why": f["official_why"] if g == "cannot" else f["cause"] if g != "pass" else "", "rows": f["rows"],
                    "official": f["eci"], "ours": f["ours"], "on_map": len(at), "column": col, **placed, "source": source})
  return lines


COLUMNS = ("state", "unit", "name", "stations", "check", "why", "rows", "ours", "official", "on_map", "placed", "kept", "column", "source")


def main(argv: list[str] | None = None) -> int:
  ap = argparse.ArgumentParser(description="Lok Sabha 2014, booth by booth, checked and placed")
  here = Path.cwd()
  ap.add_argument("--root", default=str(here), help="the folder of the <state>-form20 repositories (default: here)")
  ap.add_argument("--out", default="ls2014")
  ap.add_argument("--stats", default=str(here.parent / "ec-stats/export/elections"))
  ap.add_argument("--places", default=str(here.parent / "raphael-data/mapping-indias-elections"))
  ap.add_argument("--up", default="", help="uploksabha2014.csv")
  ap.add_argument("--states", nargs="*")
  a = ap.parse_args(sys.argv[1:] if argv is None else argv)
  known: dict[tuple, dict] = {}
  path = Path(a.out) / "summary.tsv"
  if path.exists():
    head, *rest = path.read_text(encoding="utf-8").splitlines()
    for x in rest:
      d = dict(zip(head.split("\t"), x.split("\t")))
      known[(d["state"], d["unit"])] = d
  for s in a.states or sorted(PLACES):
    got = build(s, a)
    if not got:
      continue
    known = {k: v for k, v in known.items() if k[0] != s}
    known.update({(x["state"], x["unit"]): x for x in got})
    c = Counter()
    for x in got:
      c[x["check"]] += x["stations"]
      c["placed"] += x.get("placed", 0)
    n = sum(x["stations"] for x in got)
    print(f"{s}: {len(got)} files, {n:,} stations; pass {c['pass']:,}, near {c['near']:,}, fail {c['fail']:,}, cannot "
          f"{c['cannot']:,}; on the map {c['placed']:,} ({c['placed'] / max(1, n):.0%})", flush=True)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(["\t".join(COLUMNS)] + ["\t".join(str(d.get(k, "") if d.get(k) is not None else "") for k in COLUMNS)
                                                          for _, d in sorted(known.items())]) + "\n", encoding="utf-8")
  return 0


if __name__ == "__main__":
  sys.exit(main())
