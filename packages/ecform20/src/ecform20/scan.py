"""`f20_scan_tables`: a scanned page's vote table read by IndicOCR in strips of rows (SPEC.md §F6.2a).

The page is turned upright and straightened (scangrid.py), its data rows found from the table's rules and cut into
strips of at most `rows` rows the page's whole width, and each strip sent to IndicOCR, which answers with the strip's
table as HTML. The HTML's rows and cells become the page's words, a line a cell, and a table block a page, so
`f20_check` adds them up as it does a text PDF's. IndicOCR is paid: in a plain run each strip's request is listed for a
batch (DOCFLOW_DEFER) and the file waits; `make ocr PAY=1` sends them (docflow.md §P11e).

Where IndicOCR's rows do not match the strip's rules one for one, or its cells the column rules, the words' boxes are
spread evenly over the strip or the table (`approximate` in the page's note); the text is IndicOCR's either way.
"""

from __future__ import annotations

import re
from functools import lru_cache
from html.parser import HTMLParser
from pathlib import Path
from typing import Any, Optional

import numpy as np
import pypdfium2 as pdfium
from PIL import Image
from pydantic import BaseModel, ConfigDict, Field

from docflow.context import Context
from docflow.task import Deferred, task
from docflow.tasks import indic as ind
from govdoc import Block, Cell, Document, GovFile, Issue, Line, Table, Word, normalize_text

from ecform20 import scangrid as sg
from ecform20.arith import num, row_status


class ScanConfig(BaseModel):
  model_config = ConfigDict(extra="forbid", frozen=True)
  rows: int = Field(default=15, ge=2)  # rows a strip at most (15 rows of 45 cells fit IndicOCR's answer)
  max_tokens: int = Field(default=6144, ge=512)  # a strip's answer at most; one cut off is asked again in halves
  flip_below: float = Field(default=0.3, ge=0, le=1)  # a page read worse than this is read again turned round
  flip_unclear: float = Field(default=0.9, ge=0, le=1)  # the same, where the header did not say which way up
  loop: int = Field(default=8, ge=3)  # this many same cells (not 0) in a row: the answer went round in a loop
  header: bool = True  # the first scanned page's header (title, constituency, candidates) read too, once a Form
  doc_type: str = "mh_form20"  # the file's one document, as docflow's one_document makes it
  id_prefix: str = "MHF20_"


class _Html(HTMLParser):
  """An answer's table rows, a cell spanning columns repeated empty after it so the columns stay in place."""

  def __init__(self) -> None:
    super().__init__()
    self.rows: list[list[str]] = []
    self.cell: Optional[list[str]] = None
    self.span = 1

  def handle_starttag(self, tag: str, attrs: list) -> None:
    if tag == "tr":
      self.rows.append([])
    elif tag in ("td", "th") and self.rows:
      self.cell, self.span = [], int(dict(attrs).get("colspan") or 1)

  def handle_endtag(self, tag: str) -> None:
    if tag in ("td", "th") and self.cell is not None:
      self.rows[-1].extend([" ".join(self.cell).strip()] + [""] * (self.span - 1))
      self.cell = None

  def handle_data(self, data: str) -> None:
    if self.cell is not None and data.strip():
      self.cell.append(data.strip())


def table_rows(doc: dict[str, Any]) -> list[list[str]]:
  """The rows of an answer's table blocks, in order, empty rows left out."""
  rows: list[list[str]] = []
  for b in doc.get("blocks") or []:
    if b.get("type") == "Table":
      p = _Html()
      p.feed(b.get("text") or "")
      rows += [r for r in p.rows if any(c for c in r)]
  return rows


def looped(row: list[str], n: int) -> bool:
  """`n` same cells in a row, not 0 and not empty: an answer that went round in a loop."""
  run, last = 0, None
  for c in row:
    run = run + 1 if c and c == last and c != "0" else 1
    last = c
    if run >= n:
      return True
  return False


def quality(rows: list[list[str]]) -> float:
  """How well a page read: the share of its rows that add up, or of its serial numbers that go up by one, the
  better of the two (a page of a table with no totals still has serials)."""
  long = [r for r in rows if sum(1 for c in r if c) >= 5]
  if not long:
    return 0.0
  ok = sum(row_status(r, version=2) == "station_ok" for r in long) / len(long)
  ser = [num(r[0]) for r in long]
  steps = sum(1 for a, b in zip(ser, ser[1:]) if a is not None and b == a + 1) / max(1, len(ser) - 1)
  return max(ok, steps)


def _same_row(a: list[str], b: list[str]) -> bool:
  """The same row read at the foot of one strip and the head of the next: the same serial numbers, or (a sliver of
  the row, its first cells cut off) the same last four cells, numbers all."""
  if len(a) > 1 and len(b) > 1 and num(a[0]) is not None and a[:2] == b[:2]:
    return True
  ta, tb = [c for c in a if c][-4:], [c for c in b if c][-4:]
  return (len(ta) == 4 and ta == tb and all(num(c) is not None for c in ta)
          and any((num(c) or 0) >= 10 for c in ta))  # not four small numbers two stations can share


def _filled(r: list[str]) -> int:
  return sum(1 for c in r if c)


Placed = tuple[list[str], list[tuple[float, float, float, float]], bool]  # a row's cells, their boxes, exact or not


TWO = re.compile(r"^(\d+)[\s.]+(\d+)$")  # a cell holding two numbers: two columns IndicOCR ran together


def even_out(rows: list[list[str]], loop: int) -> tuple[list[list[str]], list[int], int]:
  """The page's rows made as wide as most of them: a row more than twice as wide (an answer gone round in a loop)
  cut back, and in a row narrower, a cell holding two numbers split in two, from the left, until it is as wide
  (`329 329`, `3211 321`). (rows, the rows cut back, the cells split)."""
  if not rows:
    return rows, [], 0
  width = sorted(len(r) for r in rows)[len(rows) // 2]
  cut, split, out = [], 0, []
  for i, r in enumerate(rows):
    if len(r) > 2 * width or looped(r, loop):
      cut.append(i)
      r = r[:width] if len(r) > 2 * width else r
    else:
      r = list(r)
      k = 0
      while len(r) < width and k < len(r):
        m = TWO.match(r[k])
        if m:
          r[k:k + 1] = [m.group(1), m.group(2)]
          split += 1
        k += 1
    out.append(r)
  return out, cut, split


def place(gr: sg.Grid, strip: sg.Strip, rows: list[list[str]]) -> list[Placed]:
  """Each row's cells with a box on the upright image: the strip's row rules when IndicOCR found as many rows,
  else the strip's height spread evenly; the column rules when it found as many cells, else the table's width
  spread evenly."""
  out: list[Placed] = []
  x0, x1 = (gr.box[0], gr.box[1]) if gr.box else (0, gr.g.shape[1])
  one_for_one = len(rows) == len(strip.bands) and all(sg.band_rows(gr, b) == 1 for b in strip.bands)
  for j, cells in enumerate(rows):
    n = len(cells)
    exact = one_for_one
    if gr.columns and len(gr.columns) - 1 == n:
      xs = [float(x) for x in gr.columns]
    else:
      xs = [x0 + (x1 - x0) * k / n for k in range(n + 1)]
      exact = False
    boxes = []
    for k in range(n):
      if one_for_one:
        boxes.append(sg.cell_box(gr, strip.bands[j], xs[k], xs[k + 1]))
      else:
        top = strip.top + (strip.bottom - strip.top) * j / len(rows)
        boxes.append((xs[k], top, xs[k + 1], strip.top + (strip.bottom - strip.top) * (j + 1) / len(rows)))
    out.append((cells, boxes, exact))
  return out


class _Reading:
  """One page read one way up: its rows placed, the answers' keys, what went wrong."""

  def __init__(self, turn: int, gr: sg.Grid):
    self.turn, self.gr = turn, gr
    self.rows: list[Placed] = []
    self.keys: list[str] = []
    self.cut = 0
    self.loops: list[int] = []
    self.dropped = 0
    self.split = 0
    self.blank = 0

  @property
  def quality(self) -> float:
    return quality([r[0] for r in self.rows])


MIN_HEIGHT = 160  # pixels: IndicOCR's recognizer refuses a strip much thinner (a 2800 x 97 strip of one row, HTTP 400)


@lru_cache(maxsize=4)
def _refused(root: str) -> frozenset[str]:
  task = Path(root).parent if Path(root).name == "src" else Path(root)
  path = task / "refused.txt"
  return frozenset(path.read_text(encoding="utf-8").split()) if path.exists() else frozenset()


def _ask(ctx: Context, image: np.ndarray, max_tokens: int) -> tuple[dict[str, Any], str]:
  """IndicOCR's answer for an image and its key; a strip thinner than MIN_HEIGHT made that tall with white below it
  (the rows stay where they were; a strip as tall or taller is sent as it is, so its answer is the one kept). A strip
  listed in the task's refused.txt (its key; one IndicOCR refused every time it was sent) has no rows: the page is
  read without it, and its stations show as missing in the checks."""
  if image.shape[0] < MIN_HEIGHT:
    image = np.vstack([image, np.full((MIN_HEIGHT - image.shape[0], image.shape[1]), 255, image.dtype)])
  request, _ = ind.image_request(Image.fromarray(image), sg.DPI, max_tokens)
  key = ctx.key("indic", request)
  if key in _refused(str(ctx.root)):
    return {"doc": {"blocks": []}}, key
  return ctx.call("indic", request), key


def read(ctx: Context, g: np.ndarray, t: int, cfg: ScanConfig) -> Optional[_Reading]:
  """The page turned `t` read in strips; None when it has no data rows. Every strip's request is made before a
  Deferred is raised, so a batch takes the page whole."""
  gr = sg.grid(sg.turn(g, t))
  if gr.run is None:
    return None
  res = _Reading(t, gr)
  waiting: Optional[Deferred] = None
  parts: list[list[Placed]] = []
  cut = sg.strips(gr, cfg.rows)
  for i, s in enumerate(cut):
    # a last strip of one gap two rows or more high, after full strips: the table's foot to the scan's edge (its
    # rule and the page number), which IndicOCR refuses (HTTP 400); a last row of the table is one row high
    if i == len(cut) - 1 and i > 0 and len(s.bands) == 1 and (sg.band_rows(gr, s.bands[0]) >= 2
                                                             or not sg.row_has_text(gr, s.bands[0])):
      res.blank += 1
      continue
    try:
      ans, key = _ask(ctx, s.image, cfg.max_tokens)
      res.keys.append(key)
      if ind.cut_off(ans) and len(s.bands) > 1:  # asked again in two halves
        half = max(1, (sum(sg.band_rows(gr, b) for b in s.bands) + 1) // 2)
        for h in sg.strips(gr, half, s.bands[0][0], s.bands[-1][0]):
          try:  # both halves asked in the same round, the second not left for the next
            ans2, key2 = _ask(ctx, h.image, cfg.max_tokens)
          except Deferred as e:
            waiting = e
            continue
          res.keys.append(key2)
          res.cut += ind.cut_off(ans2)
          parts.append(place(gr, h, table_rows(ans2["doc"])))
        continue
      res.cut += ind.cut_off(ans)
      parts.append(place(gr, s, table_rows(ans["doc"])))
    except Deferred as e:
      waiting = e
  if waiting is not None:
    raise waiting
  for part in parts:  # a row read in two strips (a sliver of it at a strip's edge): the fuller kept
    if res.rows and part and _same_row(res.rows[-1][0], part[0][0]):
      if _filled(part[0][0]) >= _filled(res.rows[-1][0]):
        res.rows.pop()
      else:
        part = part[1:]
      res.dropped += 1
    res.rows += part
  texts, res.loops, res.split = even_out([r[0] for r in res.rows], cfg.loop)
  res.rows = [(t, boxes if len(boxes) == len(t) else _respread(boxes, len(t)), exact and len(boxes) == len(t))
              for t, (_, boxes, exact) in zip(texts, res.rows)]
  return res


def _respread(boxes: list, n: int) -> list:
  """A row's cell boxes shared out again over `n` cells (a row cut back, or a cell split)."""
  x0, x1 = boxes[0][0], boxes[-1][2]
  y0, y1 = min(b[1] for b in boxes), max(b[3] for b in boxes)
  return [(x0 + (x1 - x0) * k / n, y0, x0 + (x1 - x0) * (k + 1) / n, y1) for k in range(n)]


def render(pdf: Any, n: int) -> np.ndarray:
  return np.asarray(pdf[n - 1].render(scale=sg.DPI / 72, grayscale=True).to_pil().convert("L"))


PICTURED = 0.6  # of the page: pictures covering this much of it make it a scan, whatever text it has


def pictured(page: Any) -> bool:
  """Whether pictures cover most of a page (one, or several side by side): a scan."""
  w, h = page.get_size()
  area = 0.0
  for o in page.get_objects(max_depth=2):
    if o.type == pdfium.raw.FPDF_PAGEOBJ_IMAGE:
      x0, y0, x1, y1 = o.get_bounds()
      area += max(0.0, min(x1, w) - max(x0, 0.0)) * max(0.0, min(y1, h) - max(y0, 0.0))
  return area >= PICTURED * w * h


def _line_pages(file: GovFile) -> dict[str, int]:
  word_page = {w.id: p.page for p in file.pages for w in p.words}
  return {ln.id: word_page.get(ln.words[0], 0) for ln in file.lines}


def _clamp(b: tuple[float, ...], width: int, height: int) -> tuple[int, int, int, int]:
  """A box on the page, at least a pixel wide and high, inside it: a cell spread past the page's edge (a strip's
  table wider than the rules gave, on a bent page) keeps the part on the page, or a pixel at its edge."""
  x0 = min(max(0, int(b[0])), width - 1)
  y0 = min(max(0, int(b[1])), height - 1)
  return x0, y0, max(x0 + 1, min(width, round(b[2]))), max(y0 + 1, min(height, round(b[3])))


def _build(ctx: Context, scan: sg.Scan, page: Any, sx: float, sy: float,
           rows: list[tuple[list[str], list[tuple[float, float, float, float]]]],
           header: bool = False) -> tuple[list[Word], list[Line], list[Cell]]:
  """Words, lines and cells from rows of cell texts and their boxes on the upright image: a word a token, its box
  the cell's shared out by length and taken back onto the page; a line a cell."""
  words: list[Word] = []
  lines: list[Line] = []
  cells: list[Cell] = []
  for r, (texts, boxes) in enumerate(rows):
    for c, (text, box) in enumerate(zip(texts, boxes)):
      # as GovDoc keeps text: IndicOCR writes ड़ as one character, NFC as two
      tokens = [t for t in map(normalize_text, text.split()) if t]
      if not tokens:
        cells.append(Cell(id=f"r{r}c{c}", header=header))
        continue
      total = sum(len(t) for t in tokens) + len(tokens) - 1
      x, ids = box[0], []
      for tok in tokens:
        w = (box[2] - box[0]) * len(tok) / total
        b = scan.back((x, box[1], x + max(w, 1.0), box[3]), sx, sy)
        bbox = _clamp(b, page.width, page.height)
        word = Word(id=ctx.new_id("w"), text=tok, bbox=bbox)
        words.append(word)
        ids.append(word.id)
        x += (box[2] - box[0]) * (len(tok) + 1) / total
      line = Line(id=ctx.new_id("l"), words=ids, run=ctx.run_id)
      lines.append(line)
      cells.append(Cell(id=f"r{r}c{c}", lines=[line.id], header=header))
  return words, lines, cells


def header_image(gr: sg.Grid) -> Optional[np.ndarray]:
  """The upright page above its data rows, the page's whole width: the title, the constituency and the table's
  header (the candidates). None when there is not three rows' height of it."""
  if gr.run is None:
    return None
  top = int(min(gr.rules[gr.run[0]][1])) + 2
  return gr.g[:top, :] if top >= 3 * max(gr.pitch, 10) else None


def header_rows(doc: dict[str, Any], width: int, height: int) -> tuple[list, list]:
  """An answer for the header: its table's rows with each cell's box (the table block's box shared out evenly),
  and its other text blocks as single-cell rows on their own boxes. ([table rows], [text rows])."""
  table, text = [], []
  for b in doc.get("blocks") or []:
    box = b.get("bbox_xyxy") or [0, 0, width, height]
    if b.get("type") == "Table":
      p = _Html()
      p.feed(b.get("text") or "")
      rows = [r for r in p.rows if any(c for c in r)]
      for j, cells in enumerate(rows):
        y0 = box[1] + (box[3] - box[1]) * j / len(rows)
        y1 = box[1] + (box[3] - box[1]) * (j + 1) / len(rows)
        n = len(cells)
        table.append((cells, [(box[0] + (box[2] - box[0]) * k / n, y0, box[0] + (box[2] - box[0]) * (k + 1) / n, y1)
                              for k in range(n)]))
    elif (b.get("text") or "").strip():
      t = re.sub(r"<[^>]+>", " ", b["text"])
      t = re.sub(r"[#*_`]+", " ", t)
      t = " ".join(t.split())
      if t:
        text.append(([t], [tuple(box)]))
  return table, text


@task(name="f20_scan_tables", version=6, tool="splitter",
      writes=["pages", "lines", "blocks", "tables", "documents", "issues"], uses=["profiles"], reads_source=True)
def f20_scan_tables(file: GovFile, config: ScanConfig, ctx: Context) -> GovFile:
  """Every file's one document, after its scanned pages are read. The pages tagged `text_layer: bad`, and those a
  picture covers whatever the scanner's text on them (`pictured`; its words dropped, `f20:scan_text_dropped`; the words of this task's earlier reading
  are taken off and the page read again), each read in strips: the turn the grid's shape gives first, and turned
  round when that read badly (`flip_below`, `flip_unclear`). Words a cell (a cell's text split at spaces, its box
  shared out by length), a line a cell, a table block a page in the file's page order. Then the document, as
  docflow's `one_document` makes it: every block in flow, its id `id_prefix` and the file id.

  A splitter, not a table builder: docflow sets a builder's whole layer aside before it runs (every table block's
  cells, the text pages' too, in a file partly scanned), and a splitter's only the documents.

  Issues: `f20:scan_no_rows` (a page with no table of rules: blank, a signature page), `f20:scan_loop` (rows of an
  answer gone round in a loop), `f20:scan_cut` (a strip still cut off in halves). The page's note: the turn, why,
  the tilt, rows, quality, the answers' keys."""
  pdf = pdfium.PdfDocument(ctx.source_path().read_bytes())
  pages = {p.page: p for p in file.pages}
  line_page = _line_pages(file)
  notes: dict[str, Any] = {}
  issues: list[Issue] = []
  new: dict[int, tuple[list[Word], list[Line], list[Block]]] = {}
  first: Optional[tuple] = None  # the first page read: its header is read too
  waiting: Optional[Deferred] = None
  # pages this task read before: their words are its own, read again (the runner takes its earlier lines and blocks
  # away when the step runs again, not the words it put on the page)
  ours = {r.id for r in file.runs if r.name == "f20_scan_tables" and r.id != ctx.run_id}
  # and what it built on them, should any be left: lines, table blocks, issues of an earlier run of this task
  file.lines = [ln for ln in file.lines if ln.run not in ours]
  file.blocks = [b for b in file.blocks if b.run not in ours]
  file.issues = [i for i in file.issues if i.run not in ours]

  def issue(code: str, severity: str, n: int, message: str, details: dict, target: Optional[str] = None) -> None:
    issues.append(Issue(id=ctx.new_id("i"), code=code, severity=severity, page=n, target=target, run=ctx.run_id,
                        message=f"page {n}: {message}", details=details))

  bad = {t.page for t in file.tags if t.name == "text_layer" and t.value == "bad" and t.page is not None}
  # a scan with the scanner's own text: invisible, it is left unread by the text step but the page not tagged bad
  # (core:text_unread); drawn over or under the picture, it is dropped here with what was built on it. Read as any scan
  bad |= {n for n in ctx.pages() if n not in bad and n in pages and not pages[n].words and pictured(pdf[n - 1])}
  over = {n for n in ctx.pages() if n in pages and pages[n].words and pages[n].run not in ours and pictured(pdf[n - 1])}
  if over:
    bad |= over
    words_gone = {w.id for n in over for w in pages[n].words}
    lines_gone = {ln.id for ln in file.lines if any(w in words_gone for w in ln.words)}
    blocks_gone = {b.id for b in file.blocks if any(x in lines_gone for x in b.lines or [])}
    gone = words_gone | lines_gone | blocks_gone
    file.blocks = [b for b in file.blocks if b.id not in blocks_gone]
    file.lines = [ln for ln in file.lines if ln.id not in lines_gone]
    file.issues = [i for i in file.issues if i.target not in gone]
    for n in sorted(over):
      pages[n].words = []
      pages[n].run = ctx.run_id
      issue("f20:scan_text_dropped", "info", n, "a scan with a scanner's text; the text dropped, the picture read", {})
  for n in ctx.pages():
    if n not in bad:
      continue
    page = pages.get(n)
    if page is None or not page.sized:
      continue
    if page.words and page.run in ours:
      page.words = []
      page.run = ctx.run_id
    if page.words:
      issue("f20:scan_skipped", "info", n, "the page has a scanner's text; not read in strips",
            {"words": len(page.words)})
      continue
    g = render(pdf, n)
    order, why = sg.orient(g)
    try:
      best = read(ctx, g, order[0], config)
      if best is not None and best.quality < (config.flip_unclear if why.endswith("unclear") else config.flip_below):
        other = read(ctx, g, order[1], config)
        if other is not None and other.quality > best.quality:
          best, why = other, why + "; turned round: read better"
    except Deferred as e:
      waiting = e
      continue
    if best is None or not best.rows:
      issue("f20:scan_no_rows", "info", n, "no table of rules found (blank, or a page of signatures)",
            {"why": why})
      notes[str(n)] = {"rows": 0, "why": why}
      continue
    scan = sg.Scan(width=g.shape[1], height=g.shape[0], turn=best.turn, angle=best.gr.angle)
    sx, sy = page.width / g.shape[1], page.height / g.shape[0]
    approx = sum(not exact for _, _, exact in best.rows)
    words, lines, cells = _build(ctx, scan, page, sx, sy, [(t, bx) for t, bx, _ in best.rows])
    if not lines:
      issue("f20:scan_no_rows", "info", n, "IndicOCR found no table in the strips", {"why": why})
      continue
    block = Block(id=ctx.new_id("b"), type="table", lines=[ln.id for ln in lines],
                  joins="n" * (len(lines) - 1), run=ctx.run_id)
    block.table = Table(run=ctx.run_id, cells=cells)
    new[n] = (words, lines, [block])
    if config.header and first is None:
      first = (n, best, scan, sx, sy)
    for i in best.loops:
      issue("f20:scan_loop", "warning", n, f"row {i}: IndicOCR's answer went round in a loop",
            {"row": i, "cells": best.rows[i][0]}, target=block.id)
    if best.cut:
      issue("f20:scan_cut", "warning", n, f"{best.cut} strip(s) cut off even in halves", {"cut": best.cut},
            target=block.id)
    notes[str(n)] = {"turn": best.turn, "why": why, "tilt": round(best.gr.angle, 2), "rows": len(best.rows),
                     "grid_rows": best.gr.rows, "quality": round(best.quality, 3), "approximate": approx,
                     "joined": best.dropped, "split": best.split, "blank_strips": best.blank, "answers": best.keys}
    ctx.metric("pages", 1)
    ctx.metric("rows", len(best.rows))
  if first is not None:  # the Form's header, once: above the first page's data rows
    n, best, scan, sx, sy = first
    img = header_image(best.gr)
    if img is not None:
      try:
        ans, key = _ask(ctx, img, config.max_tokens)
        table, text = header_rows(ans["doc"], img.shape[1], img.shape[0])
        hb: list[Block] = []
        hw, hl = [], []
        for rows, kind in ((text, "paragraph"), (table, "table")):
          if not rows:
            continue
          w_, l_, c_ = _build(ctx, scan, pages[n], sx, sy, rows, header=True)
          if not l_:
            continue
          blk = Block(id=ctx.new_id("b"), type=kind, lines=[ln.id for ln in l_],
                      joins=("n" if kind == "table" else "s") * (len(l_) - 1), run=ctx.run_id)
          if kind == "table":
            blk.table = Table(run=ctx.run_id, cells=c_)
          hb.append(blk)
          hw += w_
          hl += l_
        if hb:
          words, lines, blocks_ = new[n]
          new[n] = (hw + words, hl + lines, hb + blocks_)
        notes.setdefault(str(n), {})["header"] = {"answer": key, "table_rows": len(table), "texts": len(text),
                                                   "cut": ind.cut_off(ans)}
      except Deferred as e:
        waiting = e
  if waiting is not None:
    raise waiting
  for n in sorted(new):  # the page's table block after the blocks of the pages before it
    words, lines, blocks_ = new[n]
    pages[n].words.extend(words)
    pages[n].run = ctx.run_id  # the page's words are this run's now (a changed page carries its run, as page_ocr's)
    file.lines.extend(lines)
    at = len(file.blocks)
    for i, b in enumerate(file.blocks):
      if b.lines and line_page.get(b.lines[0], 0) > n:
        at = i
        break
    file.blocks[at:at] = blocks_
    line_page.update({ln.id: n for ln in lines})
  file.issues.extend(issues)
  blocks = [b.id for b in file.blocks if b.in_flow]
  file.documents = [Document(id=config.id_prefix + file.file_id.removeprefix("f_"), doc_type=config.doc_type,
                             profile_version=ctx.data_version("profiles") or "1", block_ids=blocks,
                             run=ctx.run_id)] if blocks else []
  ctx.note("pages", notes)
  return file
