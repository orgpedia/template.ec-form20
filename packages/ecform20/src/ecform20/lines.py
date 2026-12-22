"""`f20_lines` (line builder): docflow's `ruled_lines`, with a page's printed footer ("Page 3") on a line of its own.

The Forms made by the Election Commission's Encore system (mPDF; Karnataka's Lok Sabha 2024, and others) print a
large "Page 3" at the foot of the page, over the last rows of the vote table. By their boxes its words are in the
table's cells, and a cell's line then reads "1 279" for 279 votes. Here the footer's words are left out while the lines
are built, then put on one line, which `pdftable_finder`'s `furniture_patterns` takes out of the table (§E7.6).

A footer is the word "Page" (`footer`) with the page's own number after it on the same row, both taller than the
page's words by `taller`: never a name in the header or a number in a cell.
"""

from __future__ import annotations

from statistics import median
from typing import Optional

from docflow.context import Context
from docflow.task import task
from docflow.tasks.pdftables import RuledLinesConfig, ruled_lines
from govdoc import GovFile, Line, Page, Word
from pydantic import Field


class F20LinesConfig(RuledLinesConfig):
  footer: str = Field(default="Page", min_length=1)  # the footer's word, before the page's number
  taller: float = Field(default=1.25, gt=1)  # the footer's words are this many times the page's median word height


def footer_words(page: Page, config: F20LinesConfig) -> Optional[tuple[Word, Word]]:
  """The page's printed footer: its word and its number, or None."""
  words = [w for w in page.words if w.bbox]
  if not words:
    return None
  least = config.taller * median(w.bbox[3] - w.bbox[1] for w in words)
  tall = [w for w in words if w.bbox[3] - w.bbox[1] >= least]
  for a in tall:
    if a.text != config.footer:
      continue
    mid, height = (a.bbox[1] + a.bbox[3]) / 2, a.bbox[3] - a.bbox[1]
    for b in tall:
      if b.text == str(page.page) and b.bbox[1] <= mid <= b.bbox[3] and 0 <= b.bbox[0] - a.bbox[2] <= 2 * height:
        return a, b
  return None


@task(name="f20_lines", version=1, tool="line_builder", writes=["lines"], reads_source="fallback")
def f20_lines(file: GovFile, config: F20LinesConfig, ctx: Context) -> GovFile:
  """`ruled_lines`, the words of a page's printed footer kept out of the table's lines, on a line of their own."""
  footers = {p.page: f for p in file.pages if (f := footer_words(p, config))}
  words = {p.page: p.words for p in file.pages}
  try:
    for p in file.pages:
      if p.page in footers:
        aside = {w.id for w in footers[p.page]}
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
  return file
