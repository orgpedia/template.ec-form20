"""Three checks of each Form 20 of the elections from 2014 on, for the Open Booth Data site: made from build_doc_'s GovDoc files
alone (no PDF is read again), so they can be run at any time.

  1 rows      each polling station's candidates add up to the valid votes printed in its row
  2 totals    each candidate's votes, added up over the stations, are the Form's own printed total (the machine votes,
              before the postal votes)
  3 official  each candidate's votes, added up, are the Election Commission's (orgpedia/ec-stats, export/elections/):
              the machine votes in the assembly constituency (its figures start in 2014, as the checks do)

Each check is `pass`, `fail`, or `cannot` with why:
  no_table              no table with polling-station rows was read
  by_round              the Form gives the votes by round of counting, not by polling station
  no_total_column       no column is the sum of the candidates' (check 1)
  no_total_row          no row of totals was found (check 2)
  partial_total         the only totals found are of some of the stations (a page's, a running total), as the sum of all
                        of them is the official figure (check 2)
  total_with_postal     the only totals printed have the postal votes in them (check 2)
  no_official_figure    ec-stats has nothing for this election and constituency
  no_machine_votes      ec-stats has the candidates' totals, but not the machine votes apart (check 3)
  not_one_constituency  the file is not one assembly constituency's (check 3)

`cause` is the likeliest reason of a failure, from the three together:
  rows_missed      the printed total is the official one and our rows are short of it: we missed a station
  rows_extra       the same, and our rows are over it: a row read twice, or a wrong number
  columns_shifted  rows with a cell too few or too many (OCR leaves out a 0): they add up, but some votes are under the
                   wrong candidate
  whole_seat       the file is the whole Lok Sabha seat's, not one assembly constituency's
  misread_number   rows that do not add up, and totals that are off
  stations_missing every row adds up, there is no printed total to go by, and the sum is short of the official one
  form_differs     our sum is the Form's own total, and the official figure is another
  other_constituency  the votes are another constituency's official ones: the file is under the wrong number
  candidate_count  the Form's candidates are not as many as the official ones
  row_total_wrong  only rows fail: their candidates' votes are right in the totals, so it is the row's printed total
  unclear          none of these

A row of totals or of postal votes is not a station: known by its words, and by its numbers (a total is the sum of the
rows above it; the postal votes are the row that, added to the machine total, gives the grand total).

Written to review/f20_checks.tsv (a line a Form) and review/f20_checks.jsonl (a line a Form that fails a check: the
rows that do not add up, with their pages, the station numbers skipped between two rows, and each candidate's votes by our sum, the printed total and ec-stats).

    python -m ecform20.checks [task folder, default flow/form20/build_doc_] [--stats ec-stats/export/elections]
                                                              # JOBS=n: processes (default: all cores)
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from difflib import SequenceMatcher
from itertools import product
from pathlib import Path

from govdoc import GovFile
from govdoc.util.io import read_json

from ecform20.arith import column_numbers, num, station_id

COLUMNS = ("file", "election", "unit", "stations", "stations_ok", "stations_bad", "stations_unread", "no_total",
           "repeated", "missing", "shifted", "candidates", "valid_votes", "votes",
           "rows", "rows_why", "totals", "totals_why", "totals_ok", "official", "official_why", "official_ok",
           "ours", "printed", "eci", "postal", "cause", "matches",
           "eci_candidates", "name")

# ec-stats' state codes for this dataset's (its by-elections and Lok Sabha files name each constituency's state)
STATES = {"ap": "anp", "ar": "arp", "as": "asm", "br": "bih", "cg": "chh", "dl": "del", "ga": "goa", "gj": "guj",
          "hr": "har", "hp": "hip", "jh": "jhk", "jk": "jnk", "ka": "kar", "kl": "ker", "mh": "mah", "ml": "meg",
          "mn": "man", "mp": "mdp", "mz": "miz", "nl": "nag", "od": "odi", "pb": "pun", "py": "pud", "rj": "raj",
          "sk": "sik", "tg": "tel", "tn": "tam", "tr": "tri", "uk": "utt", "up": "utp", "wb": "web"}

TOTAL = re.compile(r"total|कुल|एकूण|एकुण|योग|बेरीज|ಒಟ್ಟು", re.I)
POSTAL = re.compile(r"postal|ballot|डाक|टपाल|ಅಂಚೆ", re.I)
SUMMING = re.compile(r"total|postal|ballot|record|polled|progressive|up ?to|cumulative|round|e\.?v\.?m|no\.? ?of ?votes|votes? of|कुल|डाक|एकूण|एकुण|योग|टपाल|"
                     r"बेरीज|ಒಟ್ಟು|ಅಂಚೆ", re.I)
ROUND = re.compile(r"\bround\b|फेरी|ಸುತ್ತು", re.I)
SINCE = 2014  # the first election year checked: ec-stats' first
STATION_MOST = 6000  # votes: no polling station has as many (at most about 1,500 electors, some auxiliary ones merged)


class Row:
  __slots__ = ("block", "row", "page", "texts", "nums", "words", "kind")

  def __init__(self, block, row, page, texts):
    self.block, self.row, self.page, self.texts = block, row, page, texts
    self.nums = [num(x) if x.strip() else 0 for x in texts]
    self.words = " ".join(x for x in texts if x.strip() and num(x) is None)
    self.kind = "station"

  def part(self, lay):
    return self.nums[lay[0]:lay[1]]

  def mended(self, lay) -> tuple[list[int], int] | None:
    """The candidates' votes and the total where words or another number run into a cell ("DOD 1": a name printed
    aslant; "Page 1 72": the page's footer): of the numbers in such cells, those with which the row adds up."""
    options, ways = [], 1
    for x, t in zip(self.nums[lay[0]:lay[1] + 1], self.texts[lay[0]:lay[1] + 1]):
      parts = [int(m) for m in re.findall(r"(?<!\d)\d{1,5}(?!\d)", t)] if len(t.split()) > 1 else []
      got = list(dict.fromkeys(([x] if x is not None else []) + parts[::-1]))
      if not got:
        return None
      if ways * len(got) > 200:
        got = got[:1] if x is not None else parts[-1:]
      ways *= len(got)
      options.append(got)
    for v in product(*options):
      if sum(v[:-1]) == v[-1]:
        return list(v[:-1]), v[-1]
    return None

  def shifted(self, lay) -> tuple[list[int], int] | None:
    """The same where the row has up to three cells too few or too many (OCR leaves out a 0, or adds one): it adds up,
    but which candidate's cell it is cannot be told, so some votes may be under the wrong one."""
    a, n = lay[0], lay[1] - lay[0]
    for d in (-1, 1, -2, 2, -3, 3):
      end = a + n + d
      if n + d >= 2 and end < len(self.nums) and None not in (seg := self.nums[a:end + 1]):
        if sum(seg[:-1]) == seg[-1] and sum(x > 0 for x in seg[:-1]) >= 2:
          return (seg[:-1] + [0] * -d if d < 0 else seg[:n]), seg[-1]
    return None


# ------------------------------------------------------------------------------------------- the rows of a Form
def numbering(v: list[int | None]) -> bool:
  """The row that numbers a Form's columns (1, 2, 3…), a few of its cells unread or empty."""
  seq = [x for x in v if x is not None]
  steps = [b - a for a, b in zip(seq, seq[1:])]
  return column_numbers(v) or (len(seq) >= 5 and seq[0] <= 3 and max(seq) <= 80
                               and sum(d == 1 for d in steps) >= (0.6 if all(d > 0 for d in steps) else 0.75) * len(steps))


def split(texts: list[str]) -> list[list[str]]:
  """Two or more stations' rows read as one ("33 34", "191 249"…, where no rule was drawn between them): each row by
  itself, when every cell of numbers has as many of them. Other cells (names) go to the first."""
  some = [x.split() for x in texts if x.strip()]
  many = [t for t in some if len(t) > 1 and all(num(x) is not None or station_id(x) for x in t)]
  k = Counter(map(len, many)).most_common(1)[0][0] if many else 1
  single = sum(len(t) == 1 and num(t[0]) is not None for t in some)
  if k < 2 or k > 4 or single > 2 or len(many) < 5 or any(len(t) != k for t in many):
    return [texts]
  return [[(x.split()[i] if x.split() in many else x if i == 0 else "") for x in texts] for i in range(k)]


def table_rows(file: GovFile) -> tuple[list[Row], dict[int, list[tuple[int, list[str]]]]]:
  """(the numbered rows of every table, in order; {table width: [(row, texts)] of the rows of words above them, for
  the candidates' names})."""
  ix = file.index()
  out: list[Row] = []
  heads: dict[int, list] = {}
  for b in file.blocks:
    if b.table is None:
      continue
    body: dict[int, dict[int, str]] = {}
    head: dict[int, dict[int, str]] = {}
    pages: dict[int, int] = {}
    for c in b.table.cells:
      if c.repeat_of:
        continue
      r, k = map(int, c.id[1:].split("c"))
      (head if c.header else body).setdefault(r, {})[k] = ix.text[(b.id, c.id)][0].replace("\n", " ").strip()
      if c.lines and r not in pages:
        pages[r] = ix.page(c.lines[0])
    width = max((max(cs) + 1 for cs in [*body.values(), *head.values()]), default=0)
    texts = lambda cs: [cs.get(k, "") for k in range(width)]  # noqa: E731
    words = [(r, texts(cs)) for r, cs in sorted(head.items())]
    seen = False
    for r in sorted(body):
      t = texts(body[r])
      v, parts = [num(x) for x in t], [t]
      if (sum(x is not None for x in v) < 4 or numbering(v)) and len(parts := split(t)) == 1:
        if not seen:
          words.append((r, t))
        continue
      seen = True
      out += [Row(b.id, r, pages.get(r), x) for x in (parts if len(parts) > 1 else split(t))]
    if words and width not in heads:
      heads[width] = words
  return out, heads


def numbered(row: Row) -> bool:
  """The row starts with a station's number, alone or with the station's name after it."""
  first = next((x for x in row.texts if x.strip()), "")
  return num(first) is not None or station_id(first) or bool(re.match(r"\s*\d", first))


def layout_of(rows: list[Row]) -> dict[int, tuple[int, int, float]]:
  """{table width: (first candidate's column, the valid votes' column, share of the rows it adds up in)}: the run of
  columns that adds up to the column after it in the most rows of the Form (of two about as common, the longer), and
  for a table where that run seldom does, its own."""
  runs: dict[int, Counter] = {}
  n: Counter = Counter()
  for row in rows:
    v = row.nums
    w = len(v)
    n[w] += 1
    c = runs.setdefault(w, Counter())
    for s in range(0, min(7, w)):
      total = some = 0
      for j in range(s, w - 1):
        if v[j] is None:
          break
        total += v[j]
        some += v[j] > 0
        if j > s and some >= 2 and v[j + 1] == total:
          c[(s, j + 1)] += 1

  def best(c: Counter) -> tuple[int, int]:
    top = max(c.values())
    return max(((k, m) for k, m in c.items() if m >= 0.95 * top), key=lambda x: (x[0][1] - x[0][0], x[1]))[0]

  whole = sum(runs.values(), Counter())
  if not whole:
    return {}
  form = best(whole)
  out = {}
  for w, c in runs.items():
    if c:
      k = best(c)
      k = form if form[1] < w and c[form] >= 0.3 * c[k] else k
      out[w] = (*k, c[k] / n[w])
  return out


def total_apart(rows: list[Row]) -> list[Row]:
  """Rows whose valid votes stand one to three cells after the candidates' (NOTA between them, as in Kerala; or
  rejected votes): the total moved next to the candidates, where that makes at least half of the rows add up."""
  runs: Counter = Counter()
  for row in rows:
    v = row.nums
    for s in range(0, min(5, len(v))):
      total = some = 0
      for j in range(s, len(v) - 2):
        if v[j] is None:
          break
        total += v[j]
        some += v[j] > 0
        if j > s and some >= 2:
          for gap in (1, 2, 3):
            if j + 1 + gap < len(v) and v[j + 1 + gap] == total and any(v[j + 1:j + 1 + gap]):
              runs[(s, j + 1, gap)] += 1
  if not runs:
    return rows
  top = max(runs.values())
  if top < 0.5 * len(rows):
    return rows
  # the longest run of about the most rows: columns of no votes belong to the candidates' side
  (_, j, gap), _ = max(((k, m) for k, m in runs.items() if m >= 0.95 * top), key=lambda x: (x[0][1] - x[0][0], x[1]))
  return [Row(r.block, r.row, r.page, r.texts[:j] + [r.texts[j + gap]] + r.texts[j:j + gap] + r.texts[j + gap + 1:])
          if len(r.texts) > j + gap else r for r in rows]


def serial(row: Row) -> int | None:
  """The station's number a row starts with (12, 12A, "12 Khanpur"), or that a label is printed over ("TOTAL 280")."""
  first = next((x for x in row.texts if x.strip()), "")
  m = re.match(r"\s*(\d{1,4})\b", first) or re.search(r"\b(\d{1,4})\s*$", first)
  return num(first) if num(first) is not None else int(m.group(1)) if m else None


def skipped(rows: list[Row]) -> list[dict]:
  """The station numbers missing between one station row and the next, where a Form numbers its stations 1, 2, 3…"""
  got = [(serial(r), r.page) for r in rows if r.kind in ("station", "repeat")]
  both = [(a, b, p) for (a, _), (b, p) in zip(got, got[1:]) if a is not None and b is not None]
  if len(both) < 10 or sum(b - a in (0, 1) for a, b, _ in both) < 0.85 * len(both) or (
      sum(b - a == 1 for a, b, _ in both) < 0.6 * len(both)):
    return []
  have = {n for n, _ in got}
  return [{"number": n, "page": p} for a, b, p in both if 1 < b - a <= 6 for n in range(a + 1, b) if n not in have]


def sort_rows(rows: list[Row], lay: dict) -> None:
  """Each row's kind: station, total, postal, or repeat (a station's row printed or read a second time)."""
  last = None
  for r in rows:
    if SUMMING.search(r.words) and not numbered(r):
      if last is not None and serial(r) == last + 1:  # the last station, "TOTAL" printed over its number
        last += 1
        continue
      r.kind = "postal" if POSTAL.search(r.words) and not TOTAL.search(r.words) else "total"
    else:
      last = serial(r)
  known = [(r, r.part(lay[len(r.nums)])) for r in rows if len(r.nums) in lay]
  known = [(r, p) for r, p in known if None not in p]
  # by their numbers: a row with more votes than a station can have, that adds up, is a total; so is one that is the
  # sum of the stations so far, or since the last total (a page's)
  so_far: dict[int, list[int]] = {}
  since: dict[int, list[int]] = {}
  count: Counter = Counter()
  seen: set = set()
  for r, p in known:
    if r.kind != "station":
      since.pop(len(p), None)
      continue
    j = lay[len(r.nums)][1]
    s = so_far.setdefault(len(p), [0] * len(p))
    if (sum(p) > STATION_MOST and sum(p) == r.nums[j]) or (count[len(p)] >= 2 and sum(p) and (
        p == s or p == since.get(len(p)))):
      r.kind = "total"
      since.pop(len(p), None)
      continue
    key = tuple(r.texts)
    if sum(p) > 50 and numbered(r) and key in seen:
      r.kind = "repeat"
      continue
    seen.add(key)
    count[len(p)] += 1
    q = since.setdefault(len(p), [0] * len(p))
    for i, x in enumerate(p):
      s[i] += x
      q[i] += x
  # machine total + postal votes = grand total, among the last rows (in any words, or none)
  tail = known[-12:]
  for i, (a, pa) in enumerate(tail):
    if sum(pa) <= STATION_MOST and a.kind == "station":
      continue
    for k in range(i + 1, len(tail)):
      for q in range(k + 1, len(tail)):
        (b, pb), (c, pc) = tail[k], tail[q]
        if len(pa) == len(pb) == len(pc) and sum(pb) and sum(pb) < sum(pa) and all(
            x + y == z for x, y, z in zip(pa, pb, pc)):
          a.kind, b.kind, c.kind = "total", "postal", "total"


# ------------------------------------------------------------------------------------------- the candidates
def names_of(heads: dict, width: int, lay: tuple) -> list[str]:
  """The candidates' names as the Form prints them over their columns ('' where none)."""
  out = [""] * (lay[1] - lay[0])
  for _, t in heads.get(width, []):
    if sum(bool(x.strip()) for x in t[lay[0]:lay[1]]) < 2 and lay[1] - lay[0] > 2:
      continue  # a line across the table: the Form's title
    for i, x in enumerate(t[lay[0]:lay[1]]):
      if x.strip() and num(x) is None and len(out[i]) < 80:
        out[i] = (out[i] + " " + x.strip()).strip()
  return out


NOTA = re.compile(r"\bnota\b|none of the|नोटा|वरील", re.I)
REJECTED = re.compile(r"reject|नाकार|अस्वीकृत|प्रतिक्षेपित", re.I)


def alike(a: str, b: str) -> float:
  """How alike two names are, whatever the order of their words (0 to 1)."""
  x, y = (" ".join(sorted(re.findall(r"[a-z]{2,}", s.lower()))) for s in (a, b))
  return SequenceMatcher(None, x, y).ratio() if x and y else 0.0


def pair(ours: list[int], names: list[str], eci: list[dict], printed: list | None = None) -> list[int | None]:
  """For each of our candidates, its place in the official list. By our votes or the Form's printed totals, whichever
  are the official ones for more candidates: where they are for half or more, those first (by name where two have the
  same), then the rest by votes and names together, the surest pair first. (Where few are, one that is may be so by
  chance: a station missed, and one candidate's votes come out as another's.)"""
  votes = Counter(o["votes"] for o in eci)
  hits = lambda v: sum((Counter(v) & votes).values())  # noqa: E731
  if printed and None not in printed and hits(printed) > hits(ours):
    ours = printed
  mostly = hits(ours) * 2 >= len(ours)
  cost = []
  for i, x in enumerate(ours):
    for k, o in enumerate(eci):
      off = abs(x - o["votes"]) / max(o["votes"], x, 20)
      cost.append((mostly and off > 0, off - 0.6 * alike(names[i], o["name"]), i, k))
  got: list[int | None] = [None] * len(ours)
  used: set = set()
  for _, _, i, k in sorted(cost):
    if got[i] is None and k not in used:
      got[i] = k
      used.add(k)
  return got


# ------------------------------------------------------------------------------------------- one Form
def read_form(path: Path, keep: bool = False) -> dict:
  """A Form's rows and sums: everything the checks need, but the official figures. `keep`: each station's row too."""
  rows, heads = table_rows(GovFile.model_validate(read_json(path)))
  return figures(path.name.split(".pdf")[0].removesuffix(".govdoc.json.zst"), rows, heads, keep)


def figures(name: str, rows: list[Row], heads: dict, keep: bool = False) -> dict:
  """`read_form`'s, from rows however they were read (a web page's or a spreadsheet's Form)."""
  parts = name.split(".")
  out = {"file": name, "election": parts[1] if len(parts) > 2 else "", "unit": parts[2] if len(parts) > 2 else "",
         "stations": 0, "stations_ok": 0, "stations_bad": 0, "stations_unread": 0, "no_total": 0, "repeated": 0,
         "candidates": 0, "valid_votes": 0, "votes": 0, "sums": [], "names": [], "print": None, "grand": None,
         "post": None, "bad_rows": [], "gaps": [], "missing": 0, "shifted": 0,
         "by_round": False, "station_rows": []}
  lay = layout_of([r for r in rows if numbered(r)] or rows)
  if rows and max((x[2] for x in lay.values()), default=0) < 0.2:
    rows = total_apart(rows)
    lay = layout_of([r for r in rows if numbered(r)] or rows)
  # a Form by round of counting: rows numbered 1, 2, 3… of some thousands of votes each
  each = sorted(sum(r.part(at)) for r in rows if numbered(r) and (at := lay.get(len(r.nums))) and None not in r.part(at))
  titled = any(ROUND.search(" ".join(t[:2])) for h in heads.values() for _, t in h[-3:])
  if each and len(each) <= 60 and each[len(each) // 2] > (1500 if titled else 3000):
    out["by_round"] = True
    return out
  sort_rows(rows, lay)
  out["gaps"] = skipped(rows)
  out["missing"] = len(out["gaps"])
  sums: dict[int, list[int]] = {}
  good: dict[int, list[int]] = {}
  many: Counter = Counter()
  width_of: dict[int, int] = {}
  part = 0  # goes up at each row of totals: where one constituency may end and the next begin
  for r in rows:
    if r.kind == "repeat":
      out["repeated"] += 1
    part += r.kind in ("total", "postal")
    if r.kind != "station":
      continue
    out["stations"] += 1
    at = lay.get(len(r.nums))
    if at is None or at[2] < 0.2:
      out["no_total"] += 1
      continue
    p, total = r.part(at), r.nums[at[1]]
    if total is None or None in p or sum(p) != total:
      if v := r.mended(at):
        p, total = v
      elif v := r.shifted(at):
        p, total = v
        out["shifted"] += 1
    if total is None or None in p:
      out["stations_unread"] += 1
      out["bad_rows"].append({"page": r.page, "row": r.row, "station": r.texts[0][:12], "why": "unread",
                              "cells": [x[:12] for x in r.texts[at[0]:at[1] + 1]]})
      continue
    n = len(p)
    many[n] += 1
    if keep:  # (the cells before the votes: serial, number, name), its page, the votes, the total
      out["station_rows"].append((r.texts[:at[0]], r.page, list(p), total, part))
    width_of.setdefault(n, len(r.nums))
    out["votes"] += total
    s, g = sums.setdefault(n, [0] * n), good.setdefault(n, [0] * n)
    ok = sum(p) == total
    for i, x in enumerate(p):
      s[i] += x
      g[i] += x if ok else 0
    if ok:
      out["stations_ok"] += 1
      out["valid_votes"] += total
    else:
      out["stations_bad"] += 1
      out["bad_rows"].append({"page": r.page, "row": r.row, "station": r.texts[0][:12], "why": "sum",
                              "added": sum(p), "printed": total})
  if not many:
    return out
  n = many.most_common(1)[0][0]
  out["candidates"], out["sums"] = n, sums[n]
  out["names"] = names_of(heads, width_of[n], lay[width_of[n]])

  # the printed totals: the machine votes' where known by structure or words, else the row nearest our sum
  totals, postal = [], []
  for r in rows:
    at = lay.get(len(r.nums))
    if r.kind in ("total", "postal") and at and at[1] - at[0] == n and None not in r.part(at):
      t = [None if x == 0 and not c.strip() else x for x, c in zip(r.part(at), r.texts[at[0]:at[1]])]
      if sum(x is None for x in t) * 4 > n:  # a row with a few of its totals printed (a page's part)
        continue
      (postal if r.kind == "postal" else totals).append(t)
  whole = lambda t: sum(g if x is None else x for x, g in zip(t, good[n]))  # noqa: E731
  floor = 0.7 * sum(good[n])
  totals = [t for t in totals if whole(t) and whole(t) >= floor]
  if totals:
    near = lambda t: (-sum(x == y for x, y in zip(t, sums[n])),  # noqa: E731
                      sum(abs(x - y) for x, y in zip(t, sums[n]) if x is not None))
    evm = min(totals, key=near)
    for p in postal:  # machine + postal = grand: the machine total is the one before
      for a in totals:
        if None not in a and None not in p and [x + y for x, y in zip(a, p)] in totals:
          evm, out["post"] = a, p
    out["print"] = evm
    if postal and out["post"] is None:
      out["post"] = postal[-1]
  return out


# ------------------------------------------------------------------------------------------- the official figures
def official(folder: Path, state: str) -> dict[tuple[str, str], dict]:
  """{(election, ac12): {"candidates": [{name, party, votes}], "nota", "name", "machine"}} for one state."""
  code, out = STATES.get(state), {}
  seats: dict[tuple[str, str], dict] = {}
  if not code or not folder.is_dir():
    return out
  for path in sorted(folder.glob("*.json")):
    if path.name.split(".")[0] not in (code, "ind"):
      continue
    d = json.loads(path.read_text(encoding="utf-8"))
    kind, year = d["election"]["kind"], str(d["election"]["year"])
    for c in d["constituencies"]:
      if c["state"] != code or not c.get("candidates"):
        continue
      if c["house"] == "assembly":
        poll = ((c.get("dates") or {}).get("poll") or year)[:4]
        key = (f"ae-{year}" if kind == "assembly" else f"ab-{poll}", f"ac{c['no']}")
        votes = [(x.get("votes") or {}).get("evm") for x in c["candidates"]]
        out[key] = {"name": c["name"], "nota": (c.get("votes") or {}).get("nota_evm"), "machine": None not in votes,
                    "candidates": [{"name": x["name"], "party": x["party"], "votes": v}
                                   for x, v in zip(c["candidates"], votes)]}
        continue
      by = {x["rank"]: x for x in c["candidates"]}
      poll = ((c.get("dates") or {}).get("poll") or year)[:4]
      for g in c.get("segments") or []:
        votes = [x for x in g["votes"] if x["rank"] in by]
        election = f"ge-{year}" if kind == "lok_sabha" else f"gb-{poll}"
        seat = seats.setdefault((election, f"pc{c['no']}"), {"machine": True, "candidates": {}})["candidates"]
        for x in votes:
          seat[x["rank"]] = seat.get(x["rank"], 0) + (x["evm"] or 0)
        out[(election, f"ac{g['no']}")] = {
          "name": g["name"], "nota": g.get("nota_evm"), "machine": all(x["evm"] is not None for x in votes),
          "candidates": [{"name": by[x["rank"]]["name"], "party": by[x["rank"]]["party"], "votes": x["evm"]}
                         for x in votes]}
  for key, seat in seats.items():
    out[key] = {"machine": True, "candidates": [{"votes": v} for v in seat["candidates"].values()]}
  return out


def year_of(name: str) -> int:
  m = re.search(r"-(\d{4})", name)
  return int(m.group(1)) if m else 0


def base(unit: str) -> str:
  return re.sub(r"-\d+$", "", unit)


def whose(ours: list[int], others: dict[str, dict]) -> str:
  """The constituency whose official votes ours are (at least 8 in 10 of the candidates with 20 votes or more), if any."""
  big = [x for x in ours if x >= 20]
  for unit, o in others.items():
    votes = Counter(c["votes"] for c in o["candidates"])
    if len(big) >= 3 and sum((Counter(big) & votes).values()) >= 0.8 * len(big):
      return unit
  return ""


def judge(f: dict, off: dict | None, others: dict[str, dict] | None = None) -> dict:
  """The three checks of a Form (`read_form`'s; for one in parts, its parts added together) against `off`; `others`:
  the election's other constituencies, looked through for the one a Form that does not match belongs to."""
  n = f["candidates"]
  f.update(rows="cannot", rows_why="", totals="cannot", totals_why="", totals_ok="", official="cannot",
           official_why="", official_ok="", ours="", printed="", eci="", postal="", cause="", matches="", eci_candidates="", name=(off or {}).get("name", ""),
           table=[])
  if f.get("by_round"):
    f["rows_why"] = f["totals_why"] = f["official_why"] = "by_round"
    return f
  if not f["stations"]:
    f["rows_why"] = f["totals_why"] = "no_table"
  elif not n:
    f["rows_why"] = f["totals_why"] = "no_total_column"
  if not re.fullmatch(r"ac\d+(-\d+)?", f["unit"]):
    f["official_why"] = "not_one_constituency"
  elif off is None:
    f["official_why"] = "no_official_figure"
  elif not off["machine"]:
    f["official_why"] = "no_machine_votes"
  elif not n:
    f["official_why"] = f["rows_why"]
  if not n:
    return f
  ours, printed = f["sums"], f["print"]
  f["rows"] = "pass" if not (f["stations_bad"] or f["stations_unread"] or f["no_total"]) else "fail"
  f["ours"] = sum(ours)
  f["postal"] = sum(x or 0 for x in f["post"]) if f["post"] else ""

  # check 3 first: whether our sum is the official one settles what a printed total is
  pairs: list = [None] * n
  same = False
  if not f["official_why"]:
    eci = list(off["candidates"])
    f["eci_candidates"] = len(eci)
    blank = 0 in ours  # a column of nothing: not NOTA's, which has votes
    role = ["nota" if NOTA.search(x) else "rejected" if REJECTED.search(x) else "" for x in f["names"]]
    if n > len(eci) and off["nota"] is not None and (
        "nota" in role or (n == len(eci) + 1 and not (blank and off["nota"]))):
      eci.append({"name": "NOTA", "party": "NOTA", "votes": off["nota"]})
    pairs = pair(ours, [x if r != "nota" else "NOTA" for x, r in zip(f["names"], role)], eci, printed)
    hits = sum(k is not None and eci[k]["votes"] == x for x, k in zip(ours, pairs))
    extra = [x for x, k in zip(ours, pairs) if k is None]
    f["official_ok"], f["eci"] = hits, sum(o["votes"] for o in eci)
    found = {k for x, k in zip(ours, pairs) if k is not None and eci[k]["votes"] == x}
    # every official candidate's votes found: a column over is NOTA's, or of rejected or tendered votes
    same = len(found) >= 2 and all(k in found for k, o in enumerate(eci) if o["name"] != "NOTA" and o["votes"])
    f["official"] = "pass" if same else "fail"
    if not same and hits < 0.5 * n:
      f["matches"] = whose(ours, others or {})
      if f["matches"].startswith("pc") or (f["eci"] and f["ours"] > 2.5 * f["eci"]
                                           and f["stations_ok"] > 0.9 * f["stations"]):
        f.update(official="cannot", official_why="not_one_constituency", official_ok="", eci="")
    if same:
      f["official_ok"] = n
    f["count_off"] = n != len(eci) and not (len(eci) < n and not any(extra))
    f["eci_list"] = eci
  if printed is None:
    f["totals_why"] = "no_total_row"
  else:
    f["printed"] = sum(x or 0 for x in printed)
    ok = sum(y in (x, None) for x, y in zip(ours, printed))  # a total left blank is not a wrong one
    f["totals_ok"] = ok
    post, full = f["post"], None not in printed
    with_post = full and post and None not in post and all(x + y == z for x, y, z in zip(ours, post, printed))
    over = (full and all(z >= x for x, z in zip(ours, printed))
            and 0 < sum(printed) - sum(ours) <= 0.03 * sum(ours) + 20)
    if ok == n or with_post:
      f["totals"] = "pass"
      f["totals_ok"] = n
    elif same and over:
      f["totals_why"], f["totals_ok"] = "total_with_postal", ""
    elif same and all(z is None or z <= x for x, z in zip(ours, printed)):
      f["totals_why"], f["totals_ok"] = "partial_total", ""
    else:
      f["totals"] = "fail"
  eci = f.get("eci_list") or []
  for i in range(n):
    o = eci[pairs[i]] if pairs[i] is not None else None
    f["table"].append({"name": (o or {}).get("name") or f["names"][i][:60], "party": (o or {}).get("party", ""),
                       "ours": ours[i], "printed": printed[i] if printed else None, "eci": (o or {}).get("votes")})
  if f["official_why"] == "not_one_constituency":
    f["cause"] = "whole_seat" if "fail" in (f["rows"], f["totals"]) or f["matches"] else ""
    for x in f["table"]:
      x["eci"] = None
  elif "fail" in (f["totals"], f["official"]):
    f["cause"] = why(f, pairs)
  elif f["rows"] == "fail":
    f["cause"] = "row_total_wrong" if "pass" in (f["totals"], f["official"]) else "misread_number"
  return f


def why(f: dict, pairs: list) -> str:
  ours, printed, eci = f["sums"], f["print"], f.get("eci_list") or []
  if f["matches"]:
    return "other_constituency"
  if f["official"] == "fail" and f.get("count_off"):
    return "candidate_count"
  if f["official"] == "fail" and f["totals"] == "pass":
    return "form_differs"
  if f["shifted"] > f["stations_bad"] + f["stations_unread"] and f["shifted"] > 1:
    return "columns_shifted"
  target = printed
  if f["official"] == "fail" and printed is None:
    target = [eci[k]["votes"] if k is not None else None for k in pairs]
  if target and None in target:
    target = [x if x is not None else y for x, y in zip(target, ours)]
  broken = f["stations_bad"] + f["stations_unread"] + f["no_total"]
  if target and None not in target:
    d = sum(target) - sum(ours)
    if not broken and d > 0 and all(t >= x for t, x in zip(target, ours)):
      return "rows_missed" if printed is not None else "stations_missing"
    if not broken and d < 0 and all(t <= x for t, x in zip(target, ours)):
      return "rows_extra"
  if not broken and printed is None and f["eci"] and f["ours"] < 0.998 * f["eci"]:
    return "stations_missing"
  return "misread_number" if broken else "unclear"


def _safe(path: Path):
  try:
    return read_form(path)
  except Exception as err:
    return f"{path.name}: {type(err).__name__}: {err}"


def add_parts(parts: list[dict]) -> dict:
  """A constituency's Form in more than one file (ac12, ac12-2): the sums of its parts together, for check 3."""
  f = dict(max(parts, key=lambda p: p["stations"]))
  f["sums"] = [sum(x) for x in zip(*(p["sums"] for p in parts))]
  f["print"] = f["post"] = None
  return f


def each(work, files: list[Path], at_once: int = 400):
  """work(file) of each file, in order, side by side (JOBS). The processes are new every `at_once` files, so their memory
  does not grow; not by max_tasks_per_child, whose pool can stop for good (December 28: Maharashtra's 1,682 Forms)."""
  for i in range(0, len(files), at_once):
    with ProcessPoolExecutor(max_workers=int(os.environ.get("JOBS") or os.cpu_count() or 2)) as ex:
      yield from ex.map(work, files[i:i + at_once], chunksize=4)


def read_all(files: list[Path]) -> list[dict]:
  forms = []
  for i, f in enumerate(each(_safe, files), 1):
    if isinstance(f, str):  # one unreadable file is reported, not the end of the table
      print(f, file=sys.stderr)
      continue
    forms.append(f)
    if i % 200 == 0:
      print(f"{i} of {len(files)}", file=sys.stderr)
  return forms


def checked(forms: list[dict], off: dict) -> list[dict]:
  """The checks of every Form (`judge`), a constituency's parts together for the official votes."""
  groups: dict[tuple, list[dict]] = {}
  for f in forms:
    groups.setdefault((f["election"], base(f["unit"])), []).append(f)
  for key, parts in groups.items():
    others = {u: o for (e, u), o in off.items() if e == key[0] and u != key[1] and o["machine"]}
    for f in parts:
      judge(f, off.get(key), others)
    if len(parts) > 1 and len({p["candidates"] for p in parts}) == 1 and parts[0]["candidates"] and off.get(key):
      whole = judge(add_parts(parts), off.get(key))
      for f in parts:  # each part against the whole constituency would always fail
        f.update({k: whole[k] for k in ("official", "official_why", "official_ok", "eci")})
        f["cause"] = "" if "fail" not in (f["rows"], f["totals"], f["official"]) else f["cause"] or "unclear"
  return forms


def main(argv: list[str] | None = None) -> int:
  ap = argparse.ArgumentParser(description="three checks of each Form 20: its rows, its totals, the official votes")
  ap.add_argument("task", nargs="?", help="task folder (default flow/form20/build_doc_)")
  ap.add_argument("--stats", help="ec-stats' export/elections (default: $EC_STATS, or ec-stats/ beside ec-form20/)")
  ap.add_argument("--since", type=int, default=SINCE, help=f"the first year checked (default {SINCE})")
  ap.add_argument("--out", help="folder to write to (default: the task's review/)")
  a = ap.parse_args(sys.argv[1:] if argv is None else argv)
  if a.task:
    task = Path(a.task).resolve()
  else:
    from ecform20.state import find_root
    task = find_root() / "flow" / "form20" / "build_doc_"
  files = [p for p in sorted((task / "output").glob("*.govdoc.json.zst")) if year_of(p.name) >= a.since]
  if not files:
    print(f"no GovDoc files of {a.since} or later in {task / 'output'}", file=sys.stderr)
    return 2
  stats = Path(a.stats or os.environ.get("EC_STATS") or
               next((p / "ec-stats/export/elections" for p in task.parents if (p / "ec-stats/export").is_dir()),
                    "ec-stats/export/elections"))
  off = official(stats, files[0].name.split(".")[0])
  if not off:
    print(f"no official figures in {stats}: check 3 is left out", file=sys.stderr)
  forms = checked(read_all(files), off)
  out = Path(a.out) if a.out else task / "review"
  out.mkdir(parents=True, exist_ok=True)
  lines = ["\t".join(COLUMNS)] + ["\t".join(str(f[c]) for c in COLUMNS) for f in forms]
  (out / "f20_checks.tsv").write_text("\n".join(lines) + "\n", encoding="utf-8")
  with (out / "f20_checks.jsonl").open("w", encoding="utf-8") as w:
    for f in forms:
      if "fail" in (f["rows"], f["totals"], f["official"]):
        w.write(json.dumps({"file": f["file"], "rows": f["rows"], "totals": f["totals"], "official": f["official"],
                            "cause": f["cause"], "matches": f["matches"], "bad_rows": f["bad_rows"][:200],
                            "missing": f["gaps"][:200], "candidates": f["table"]},
                           ensure_ascii=False) + "\n")
  for c in ("rows", "totals", "official"):
    n = Counter(f[c] + (f" ({f[c + '_why']})" if f[c + "_why"] else "") for f in forms)
    print(f"{c:9s}", ", ".join(f"{v} {k}" for k, v in n.most_common()))
  print(f"{len(forms)} Forms: {out / 'f20_checks.tsv'}")
  return 0


if __name__ == "__main__":
  sys.exit(main())
