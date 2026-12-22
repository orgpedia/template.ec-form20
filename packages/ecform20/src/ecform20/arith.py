"""A Form 20's arithmetic on rows of text: the numbers in a row, whether they add up, and what kind of row it is.

The same rules as the table bake-off's score (poc/compare_tables/src/score.py), so build_doc_'s results can be
compared with the bake-off's: a row with at least 4 numbers is a **station row** when it starts with a serial or
station number, else a **total row** (as also when it says "total"). It **adds up** when a run of its numbers (the
candidates, with NOTA or not) sums to the number right after it (the valid votes), the run starting at one of its
first three cells. The row that numbers a Form's columns (1, 2, 3…) is not a station.

`f20_check` uses the rules' second version (`version=2`): a row whose first cells say it sums others ("Progressive
Upto Round 2", "Grand total", "Cumulative") is a total, even with a number beside the words; a station's number may
carry a letter (76(A), 9 A); and a station with no votes, or with votes for one candidate only, adds up. (A row that
starts with words is still a station when a number follows: some Forms print the station's name first.)
`f20_page_kind` keeps the first version, so the pages' kinds, and the steps after them, stay as they are.

The third version (`version=3`, December 14): an empty cell after a row's first number is 0. Some Forms print a
candidate with no votes, and the rejected and tendered votes, as blank cells (Lok Sabha 2014, 101: 15 of 297 rows added
up under the second version, 297 under the third). A cell left unread would also count as 0; the row's sum then
comes out short, so it still does not add up unless the missing number was 0.
"""


from __future__ import annotations

import re

DEVA = str.maketrans("०१२३४५६७८९", "0123456789")
NIL = {"nil", "-", "—", "–", "o"}
TOTAL_WORDS = ("total", "एकूण", "एकुण", "योग", "बेरीज")
# the second version's: words in a row's first two cells that make it a total (a running total, a grand total)
SUM_WORDS = ("progressive", "upto", "up to", "cumulative", "grand", "round", "पर्यंत", "प्रगतीशील", "एकत्रित")


def num(cell: str | None) -> int | None:
  """The number in a cell: digits (Devanagari too), commas and spaces left out; Nil and a dash are 0."""
  s = (cell or "").translate(DEVA).replace(",", "").replace(" ", "").strip()
  if s.lower() in NIL:
    return 0
  return int(s) if s.isdigit() and len(s) <= 7 else None


def adds_up(v: list[int | None], version: int = 1) -> bool:
  """A run of the row's numbers, starting at one of its first three cells (the second version: six, for the Forms
  that print a station's serial, part number, name and the like before the votes), summing to the number after
  it: with at least two of them not 0 (the first version), or (the second) also one when the run is three or more
  cells long (the candidates of a station where one was voted for; a serial and a station's number, "253 253", are not a
  sum). The second version: a station whose numbers after its first two cells are all 0 adds up (no votes)."""
  if version >= 2 and len(v) >= 5 and all(x == 0 for x in v[2:]):
    return True
  for s in range(0, 3 if version < 2 else 6):  # the second version: a Form may print up to 5 cells before its votes
    for j in range(s + 2, len(v)):
      seg = v[s:j]
      if v[j] and v[j] >= 1 and None not in seg and sum(seg) == v[j]:
        if sum(1 for x in seg if x) >= 2 or (version >= 2 and len(seg) >= 3):
          return True
  return False


STATION_ID = re.compile(r"^\d{1,4}\s*[-/(]?\s*[A-Za-z]{1,2}\)?$")


def station_id(cell: str | None) -> bool:
  """A station's number with a letter, as printed in a row's first cell: 12A, 12-A, 12 A, 76(A); Devanagari
  digits too. (A plain number is num's.)"""
  s = (cell or "").translate(DEVA).replace("`", "").strip()
  return bool(STATION_ID.match(s))


def column_numbers(v: list[int | None]) -> bool:
  """The row under a Form's header that numbers its columns: 1, 2, 3… (or 3, 4, 5…)."""
  seq = [x for x in v if x is not None]
  tail = seq[1:]  # the first may repeat ("1, 1, 2, 3…": serial and station both column 1)
  return len(tail) >= 5 and all(b - a == 1 for a, b in zip(tail, tail[1:]))


def has_total_word(row: list[str]) -> bool:
  text = " ".join(row).lower()
  return any(w in text for w in TOTAL_WORDS)


def row_status(row: list[str], version: int = 1) -> str:
  """station_ok, station_bad, total_ok, total_bad, or other: a station when its first or second cell is a number (the
  second version: or its first a station's number with a letter), and no word says it is a total (the second
  version: also a running or grand total's words in its first two cells)."""
  v = [num(c) for c in row]
  if sum(x is not None for x in v) < 4 or column_numbers(v):
    return "other"
  if version >= 3:  # an empty cell after the first number is 0 (a Form that leaves a zero blank)
    first = next(i for i, x in enumerate(v) if x is not None)
    v = [0 if x is None and i > first and not (c or "").strip() else x for i, (x, c) in enumerate(zip(v, row))]
  starts_numbered = num(row[0]) is not None or (len(row) > 1 and num(row[1]) is not None)
  summing = has_total_word(row)
  if version >= 2:
    starts_numbered = starts_numbered or station_id(row[0])
    head = " ".join(row[:2]).lower()
    summing = summing or any(w in head for w in SUM_WORDS)
  kind = "total" if summing or not starts_numbered else "station"
  return f"{kind}_{'ok' if adds_up(v, min(version, 2)) else 'bad'}"


def squeeze(rows: list[list[str]]) -> tuple[list[list[str]], list[int]]:
  """The rows without the columns empty all the way down, and the columns kept (their indexes)."""
  width = max((len(r) for r in rows), default=0)
  keep = [c for c in range(width) if any(c < len(r) and (r[c] or "").strip() for r in rows)]
  return [[r[c] if c < len(r) else "" for c in keep] for r in rows], keep
