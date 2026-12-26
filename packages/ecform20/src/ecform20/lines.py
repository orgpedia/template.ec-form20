"""`f20_lines` (line builder): docflow's `ruled_lines`, with a page's printed footer ("Page 3") on a line of its own.

The Forms made by the Election Commission's Encore system (mPDF; Karnataka's Lok Sabha 2024, and others) print a
large "Page 3" at the foot of the page, over the last rows of the vote table. By their boxes its words are in the
table's cells, and a cell's line then reads "1 279" for 279 votes. Here the footer's words are left out while the lines
are built, then put on one line, which `pdftable_finder`'s `furniture_patterns` takes out of the table (§E7.6).

A footer is the word "Page" (`footer`) with the page's own number after it on the same row, both taller than the
page's words by `taller`: never a name in the header or a number in a cell. Where a table of few candidates is set nearly as
large as the footer (Kerala, Assam, Gujarat…), size does not tell them apart: with `at_foot` (0.94), the two words are the
footer too when they end below that share of the page's height, of one size and on one line.

`of_total`: the footer may also be "Page 3 of 12" (Odisha, Andhra Pradesh, Karnataka before 2019), its four words on one row, of any size and at any height;
no cell reads so. `overprint`: a word printed twice at one spot (a bold made by printing again; the cell then reads "4", "4")
is in a line once, the second word left out of the lines (it stays among the page's words).
"""

from __future__ import annotations

from statistics import median
from typing import Any, Optional

from docflow.context import Context
from docflow.task import task
from docflow.tasks.pdftables import RuledLinesConfig, ruled_lines
from govdoc import GovFile, Line, Page, Word
from pydantic import Field, model_serializer


class F20LinesConfig(RuledLinesConfig):
  footer: str = Field(default="Page", min_length=1)  # the footer's word, before the page's number
  taller: float = Field(default=1.25, gt=1)  # the footer's words are this many times the page's median word height
  at_foot: Optional[float] = Field(default=None, gt=0.5, lt=1)  # or they end below this share of the page's height
  of_total: bool = False  # the footer may also be "Page 3 of 12"
  overprint: bool = False  # a word printed again at the same spot is left out of the lines

  @model_serializer(mode="wrap")
  def _with_foot(self, handler: Any) -> dict[str, Any]:
    """Without the settings above but `footer` and `taller`, or `short_parts`, unless set: a file's config, and so its stamp, is what it was before."""
    out = handler(self)
    if out.get("at_foot") is None:
      out.pop("at_foot", None)
    for name in ("of_total", "overprint"):
      if not out.get(name):
        out.pop(name, None)
    if out.get("short_parts") == "drop":
      out.pop("short_parts", None)
    return out


def printed_again(page: Page) -> set[str]:
  """The ids of the words printed again where the same word is: its box within a quarter of its height of the first's."""
  seen: dict[str, list[list[int]]] = {}
  again: set[str] = set()
  for w in page.words:
    if not w.bbox:
      continue
    near = (w.bbox[3] - w.bbox[1]) / 4
    boxes = seen.setdefault(w.text, [])
    x0, y0, x1, y1 = w.bbox
    for a0, b0, a1, b1 in boxes:
      if abs(x0 - a0) <= near and abs(y0 - b0) <= near and abs(x1 - a1) <= near and abs(y1 - b1) <= near:
        again.add(w.id)
        break
    else:
      boxes.append(w.bbox)
  return again


def _of_total(words: list[Word], footer: str) -> Optional[tuple[Word, ...]]:
  """The four words of "Page 3 of 12", each beside the last on one row, or None."""
  for a in words:
    if a.text != footer:
      continue
    row, height = [a], a.bbox[3] - a.bbox[1]
    for fits in (str.isdigit, "of".__eq__, str.isdigit):
      last = row[-1]
      near = [w for w in words if fits(w.text) and abs(w.bbox[1] - a.bbox[1]) <= height / 4
              and abs(w.bbox[3] - a.bbox[3]) <= height / 4 and 0 <= w.bbox[0] - last.bbox[2] <= height]
      if not near:
        break
      row.append(min(near, key=lambda w: w.bbox[0]))
    if len(row) == 4 and int(row[1].text) <= int(row[3].text):
      return tuple(row)
  return None


def footer_words(page: Page, config: F20LinesConfig, without: set[str] = frozenset()) -> Optional[tuple[Word, ...]]:
  """The page's printed footer: its word and its number (and "of 12"), or None. `without`: words not looked at."""
  words = [w for w in page.words if w.bbox and w.id not in without]
  if not words:
    return None
  if config.of_total and (whole := _of_total(words, config.footer)):
    return whole
  least = config.taller * median(w.bbox[3] - w.bbox[1] for w in words)
  tall = [w for w in words if w.bbox[3] - w.bbox[1] >= least]
  for a in tall:
    if a.text != config.footer:
      continue
    mid, height = (a.bbox[1] + a.bbox[3]) / 2, a.bbox[3] - a.bbox[1]
    for b in tall:
      if b.text == str(page.page) and b.bbox[1] <= mid <= b.bbox[3] and 0 <= b.bbox[0] - a.bbox[2] <= 2 * height:
        return a, b
  if config.at_foot is not None and page.height:
    low = [w for w in words if w.bbox[3] > config.at_foot * page.height]
    for a in low:
      if a.text != config.footer:
        continue
      height = a.bbox[3] - a.bbox[1]
      near = [b for b in low if b.text == str(page.page) and abs(b.bbox[1] - a.bbox[1]) <= 2
              and abs(b.bbox[3] - a.bbox[3]) <= 2 and 0 <= b.bbox[0] - a.bbox[2] <= height]
      if near:
        return a, min(near, key=lambda b: b.bbox[0])
  return None


@task(name="f20_lines", version=1, tool="line_builder", writes=["lines"], reads_source="fallback")
def f20_lines(file: GovFile, config: F20LinesConfig, ctx: Context) -> GovFile:
  """`ruled_lines`, the words of a page's printed footer kept out of the table's lines, on a line of their own."""
  again = {p.page: printed_again(p) if config.overprint else set() for p in file.pages}
  footers = {p.page: f for p in file.pages if (f := footer_words(p, config, again[p.page]))}
  words = {p.page: p.words for p in file.pages}
  try:
    for p in file.pages:
      aside = {w.id for w in footers.get(p.page, ())} | again[p.page]
      if aside:
        p.words = [w for w in p.words if w.id not in aside]
    file = ruled_lines(file, config, ctx)
  finally:
    for p in file.pages:
      p.words = words[p.page]
  page_of = {w.id: p.page for p in file.pages for w in p.words}
  out: list[Line] = []
  by_page: dict[int, list[Line]] = {}
  for ln in file.lines:
    by_page.setdefault(page_of[ln.words[0]], []).append(ln)
  for p in file.pages:
    out += by_page.get(p.page, [])
    if p.page in footers:
      out.append(Line(id=ctx.new_id("l"), words=[w.id for w in footers[p.page]], run=ctx.run_id))
  file.lines = out
  ctx.metric("footers", len(footers))
  if config.overprint:
    ctx.metric("printed_again", sum(len(a) for a in again.values()))
  return file
