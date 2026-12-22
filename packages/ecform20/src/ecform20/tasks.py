"""Form 20's own tasks (SPEC.md §F6), registered with docflow through the `docflow.tasks` entry point
(pyproject.toml: `ecform20 = "ecform20.tasks"`), so a flow names them like docflow's own.

* `f20_page_kind` (classifier): `page_kind` on every page (§F5.2), from the page's words alone, so it can run before
  the table steps: `votes`, `summary`, `cover`, `repeat`, `blank`, or `unread` (no words: a page left to OCR).
* `f20_check` (checker): the arithmetic of §F5.7 on the table blocks, as printed: `f20:row_sum`, `f20:column_sum`,
  `f20:no_vote_table`, and one `f20:rows_checked` (info) a file with the counts, which `python -m ecform20.report`
  adds up.
* `f20_lines` (line builder, lines.py): `ruled_lines` with a page's printed footer kept out of the table's lines, for
  the states whose Forms print it over the table (§E7.6).
* `f20_scan_tables` (splitter, scan.py): a scanned page's vote table read by IndicOCR in strips of rows (§F6.2a).

Loading this module also has docflow read IndicOCR's batch answers from the Modal Volume (volume.py).
"""

from __future__ import annotations

from statistics import median
from typing import Optional

from docflow.context import Context
from docflow.task import task
from govdoc import GovFile, Issue, Tag
from pydantic import BaseModel, ConfigDict, Field

from ecform20.arith import has_total_word, num, row_status, squeeze

PAGE_KINDS = ["votes", "summary", "cover", "repeat", "blank", "unread"]
LEFT = ("core:text_left", "core:text_unread", "core:text_by_ocr")  # a page whose text layer gave nothing usable


def word_rows(words) -> list[list[str]]:
  """A page's words in rows: by the middle of their boxes, top to bottom, each row left to right. Words closer
  than half the usual word height to a row's middle are in it."""
  boxed = [w for w in words if w.bbox]
  if not boxed:
    return []
  tol = 0.5 * median(w.bbox[3] - w.bbox[1] for w in boxed)
  rows: list[tuple[float, list]] = []  # (middle, words)
  for w in sorted(boxed, key=lambda w: (w.bbox[1] + w.bbox[3]) / 2):
    mid = (w.bbox[1] + w.bbox[3]) / 2
    if rows and abs(mid - rows[-1][0]) <= tol:
      m, ws = rows[-1]
      ws.append(w)
      rows[-1] = ((m * (len(ws) - 1) + mid) / len(ws), ws)
    else:
      rows.append((mid, [w]))
  return [[w.text for w in sorted(ws, key=lambda w: w.bbox[0])] for _, ws in rows]


class PageKindConfig(BaseModel):
  model_config = ConfigDict(extra="forbid", frozen=True)
  station_rows: int = Field(default=3, ge=1)  # a page with this many station rows is a page of the vote table
  blank_words: int = Field(default=5, ge=0)  # a page of fewer words is blank


@task(name="f20_page_kind", version=1, tool="classifier", writes=["tags"], tags={"page_kind": PAGE_KINDS})
def f20_page_kind(file: GovFile, config: PageKindConfig, ctx: Context) -> GovFile:
  """`page_kind` on each page: `votes` with `station_rows` rows that look like stations (a serial or station number,
  then at least 4 numbers), `summary` with totals but fewer stations, `repeat` when its words are those of an earlier
  page, `blank` under `blank_words` words, `unread` with no words where the text layer gave nothing (a scan left to
  OCR), else `cover`. Details: the counts it went by, and how many station rows add up."""
  left = {i.page for i in file.issues if i.code in LEFT and i.page is not None}
  seen: dict[tuple, int] = {}
  for p in file.pages:
    details: dict = {"words": len(p.words)}
    if not p.words:
      value = "unread" if p.page in left else "blank"
    elif len(p.words) < config.blank_words:
      value = "blank"
    else:
      sig = tuple(sorted(w.text for w in p.words))
      if sig in seen:
        value, details["repeats"] = "repeat", seen[sig]
      else:
        seen[sig] = p.page
        statuses = [row_status(r) for r in word_rows(p.words)]
        n = {s: statuses.count(s) for s in ("station_ok", "station_bad", "total_ok", "total_bad")}
        stations, totals = n["station_ok"] + n["station_bad"], n["total_ok"] + n["total_bad"]
        totalled = totals > 0 or any(has_total_word([w.text]) for w in p.words)
        details.update({"station_rows": stations, "station_ok": n["station_ok"], "total_rows": totals})
        value = ("votes" if stations >= config.station_rows else
                 "summary" if totalled and stations + totals > 0 else "cover")
    file.tags.append(Tag(id=ctx.new_id("t"), name="page_kind", value=value, page=p.page, details=details,
                         run=ctx.run_id))
  return file


class CheckConfig(BaseModel):
  model_config = ConfigDict(extra="forbid", frozen=True)
  max_issues: int = Field(default=200, ge=0)  # row and column issues kept a file (the counts always count all)


def _rows(file: GovFile, ix, b) -> tuple[list[int], list[list[str]], dict[int, dict[int, str]], dict[int, int],
                                          dict[int, str]]:
  """A table block's body rows: their numbers, their texts by column (squeezed), the cell ids by row and column
  kept, each row's page, and each row's first line (in its leftmost cell that has one: what an issue points at).
  Header cells and the header printed again on a later page are left out."""
  cells: dict[int, dict[int, tuple[str, str]]] = {}
  page: dict[int, int] = {}
  first: dict[int, tuple[int, str]] = {}
  for c in b.table.cells:
    if c.header or c.repeat_of:
      continue
    r, k = map(int, c.id[1:].split("c"))
    cells.setdefault(r, {})[k] = (c.id, ix.text[(b.id, c.id)][0].replace("\n", " ").strip())
    if c.lines and r not in page:
      page[r] = ix.page(c.lines[0])
    if c.lines and (r not in first or k < first[r][0]):
      first[r] = (k, c.lines[0])
  order = sorted(cells)
  width = max((max(cs) + 1 for cs in cells.values()), default=0)
  texts = [[cells[r].get(k, ("", ""))[1] for k in range(width)] for r in order]
  texts, keep = squeeze(texts)
  ids = {r: {j: cells[r][k][0] for j, k in enumerate(keep) if k in cells[r]} for r in order}
  return order, texts, ids, page, {r: line for r, (_, line) in first.items()}


@task(name="f20_check", version=3, tool="checker", writes=["issues"])
def f20_check(file: GovFile, config: CheckConfig, ctx: Context) -> GovFile:
  """§F5.7's arithmetic on the file's table blocks, read in order as one vote table (a table the layout split into a
  block a page is still one table), on the numbers as printed. `f20:row_sum`: a station row whose candidates (with
  NOTA or not) do not add up to its valid votes. `f20:column_sum`: the rows of totals after a run of station rows
  (EVM total, postal votes, votes polled), where no row has, in a column, the sum of the station rows since the last
  totals, of the station rows on its own page, or of all the station rows of the Form, either alone or with the
  totals rows above it in the run (the votes polled: EVM and postal); columns lined up from the right, as the totals
  are. `f20:no_vote_table`: no table block with a station row. `f20:pages_out_of_order` (info): the station serials
  do not rise from page to page (a scan made back to front), with the order they imply. `f20:rows_checked` (info,
  the file): the counts, for the report.

  Version 2: the rules' second version (arith.py), and each issue points at its row's first line. Version 3 (December
  14): the rules' third version (a blank cell is 0); a total is also checked against its page's stations and the
  whole Form's, so a page of totals scanned out of place (Assembly 2014, 101: page 2 holds the last stations) is
  checked as printed; pages out of order reported."""
  ix = file.index()
  count = {"tables": 0, "station_rows": 0, "station_ok": 0, "total_rows": 0, "total_ok": 0, "columns": 0,
           "columns_ok": 0}
  issues: list[Issue] = []

  def issue(code: str, page: Optional[int], target: Optional[str], message: str, details: dict,
            severity: str = "error") -> None:
    if len(issues) < config.max_issues:
      issues.append(Issue(id=ctx.new_id("i"), code=code, severity=severity, page=page, target=target,
                          run=ctx.run_id, message=(f"page {page}: " if page else "") + message, details=details))

  stream = []  # (target: the row's first line, row, numbers, status, page, cell ids), every table's body rows
  for b in file.blocks:
    if b.table is None:
      continue
    order, texts, ids, page, lines = _rows(file, ix, b)
    statuses = [row_status(t, version=3) for t in texts]
    if any(s.startswith("station") for s in statuses):
      count["tables"] += 1
      stream += [(lines.get(r, b.id), r, [num(x) if x.strip() else 0 for x in t], s, page.get(r), ids[r])
                 for r, t, s in zip(order, texts, statuses)]

  stations = [t for t in stream if t[3].startswith("station")]
  on_page: dict = {}
  for t in stations:
    on_page.setdefault(t[4], []).append(t[2])
  all_rows = [t[2] for t in stations]  # every station of the Form, wherever its page is
  since: list[list[Optional[int]]] = []  # station rows since the last totals, in the order printed
  run: list[tuple] = []  # the totals rows after them

  def col(rows: list, k: int) -> Optional[int]:
    xs = [x[-k] for x in rows if len(x) >= k]
    return None if not xs or None in xs else sum(xs)

  def totals_check() -> None:
    if len(since) < 2:
      return
    width = max(len(t[2]) for t in run)
    for k in range(1, width):
      printed = [t for t in run if len(t[2]) >= k and t[2][-k] is not None]
      if not printed:
        continue
      sums = {col(since, k), col(on_page.get(printed[0][4], []), k), col(all_rows, k)} - {None}
      if not sums or len([x for x in since if len(x) >= k]) < 2:
        continue
      count["columns"] += 1
      above = 0  # the totals rows above in the run (postal votes before the votes polled)
      ok = False
      for t in printed:
        v = t[2][-k]
        if v in sums or v - above in sums:
          ok = True
          break
        above += v
      if ok:
        count["columns_ok"] += 1
        continue
      t = printed[0]
      c = len(t[2]) - k
      issue("f20:column_sum", t[4], t[0],
            f"row {t[1]}: a total ({t[2][-k]}) that is not the sum of the stations above, on its page or in all",
            {"row": t[1], "column": c, "printed": t[2][-k], "since": col(since, k),
             "page": col(on_page.get(t[4], []), k), "all": col(all_rows, k), "cell": t[5].get(c)})

  for t in stream:
    block, r, v, s, page, ids = t
    if s.startswith("station"):
      if run:
        totals_check()
        since, run = [], []
      count["station_rows"] += 1
      count["station_ok"] += s == "station_ok"
      since.append(v)
      if s == "station_bad":
        issue("f20:row_sum", page, block, f"row {r}: the candidates do not add up to the valid votes",
              {"row": r, "cells": list(ids.values()), "numbers": v})
    elif s.startswith("total"):
      count["total_rows"] += 1
      count["total_ok"] += s == "total_ok"
      run.append(t)
  if run:
    totals_check()

  # pages out of order: each page's middle serial (the station's number, a letter after it left off; the middle, so
  # one serial misread does not move a page), pages of 5 stations or more; reported when 2 pages or more are out of
  # the longest rising run (a last page of totals, or one page with a misread serial, is not a Form out of order)
  serials: dict = {}
  for t in stations:
    if t[4] is not None and t[2] and t[2][0] is not None:
      serials.setdefault(t[4], []).append(t[2][0])
  mid = {p: sorted(v)[len(v) // 2] for p, v in serials.items() if len(v) >= 5}
  pages = sorted(mid)
  best: list[int] = []  # the longest rising run's length ending at each page
  for i, p in enumerate(pages):
    best.append(1 + max((best[j] for j in range(i) if mid[pages[j]] < mid[p]), default=0))
  misplaced = len(pages) - max(best, default=0)
  distinct = len(set(mid.values())) >= 0.8 * len(pages)  # else the first column is not the serial (all 8s, all 0s)
  if misplaced >= 2 and distinct:
    implied = sorted(pages, key=lambda p: mid[p])
    issue("f20:pages_out_of_order", None, None, f"{misplaced} pages out of the stations' order: in serial order the "
          f"pages are {implied}", {"middle_serials": {str(p): mid[p] for p in pages}, "order": implied,
                                   "misplaced": misplaced}, severity="info")
  if count["station_rows"] == 0:
    issue("f20:no_vote_table", None, None, "no table block with a station row (serial, then votes that add up or not)",
          {})
  file.issues.extend(issues)
  file.issues.append(Issue(id=ctx.new_id("i"), code="f20:rows_checked", severity="info", page=None, target=None,
                           run=ctx.run_id, details=count,
                           message=f"{count['station_ok']} of {count['station_rows']} station rows add up; "
                                   f"{count['columns_ok']} of {count['columns']} total columns"))
  return file


from ecform20 import lines as _lines, scan as _scan, volume as _volume  # noqa: E402,F401  (registers f20_lines, f20_scan_tables)

_volume.install()
