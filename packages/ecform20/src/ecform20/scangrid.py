"""A scanned Form 20 page's grid, without a model (SPEC.md §F6.2a): which way up the page is, its tilt, the table's
row lines (followed across the page, so a bent photograph's rows are found too), the table's column lines where they
are straight enough, and the strips of rows the page is cut into for IndicOCR.

Everything here works on a grey image (0 black, 255 white) indexed [y, x]: the page rendered at `DPI`. A `Scan` keeps
how that image was turned and straightened, so a box found on the upright image goes back onto the page as printed.

What the trial of December 12 measured (flow/build_doc_/logs/lines, logs/strips): the turn chosen from the grid's
shape was right on 114 of 120 pages whose serial numbers confirmed it; the row lines matched IndicOCR's rows on 118 of
144 strips; the column lines are not to be trusted on bent pages (IndicOCR's own columns are), so the strips are cut
the page's whole width.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional

import cv2
import numpy as np

DPI = 200  # the grid's sizes below are for this resolution; IndicOCR reads at it too
TURNS = {0: None, 90: cv2.ROTATE_90_CLOCKWISE, 180: cv2.ROTATE_180, 270: cv2.ROTATE_90_COUNTERCLOCKWISE}


def turn(g: np.ndarray, t: int) -> np.ndarray:
  """The image turned `t` degrees clockwise."""
  return g if TURNS[t] is None else cv2.rotate(g, TURNS[t])


def masks(g: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
  """The horizontal and the vertical rules: long thin runs of ink, a little thickened so a broken rule joins."""
  b = cv2.adaptiveThreshold(g, 255, cv2.ADAPTIVE_THRESH_MEAN_C, cv2.THRESH_BINARY_INV, 25, 15)
  h_, w = g.shape
  h = cv2.morphologyEx(b, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_RECT, (max(2, w // 40), 1)))
  h = cv2.dilate(h, cv2.getStructuringElement(cv2.MORPH_RECT, (max(2, w // 40), 3)))
  v = cv2.morphologyEx(b, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_RECT, (1, max(2, h_ // 40))))
  v = cv2.dilate(v, cv2.getStructuringElement(cv2.MORPH_RECT, (3, max(2, h_ // 40))))
  return h, v


def tilt(h: np.ndarray) -> float:
  """The page's tilt in degrees: the median slope of the rules longer than a third of the page."""
  n, lab, st, _ = cv2.connectedComponentsWithStats(h, connectivity=8)
  ang = []
  for i in range(1, n):
    x, y, w, hh, _ = st[i]
    if w < h.shape[1] // 3:
      continue
    ys, xs = np.nonzero(lab[y:y + hh, x:x + w] == i)
    if len(xs) < 50:
      continue
    ang.append(float(np.degrees(np.arctan(np.polyfit(xs, ys, 1)[0]))))
  ang = [a for a in ang if abs(a) < 5]
  return float(np.median(ang)) if ang else 0.0


def segs(prof: np.ndarray, length: int, frac: float, join: int = 4) -> list[int]:
  """The middles of the runs of a profile above `frac` of `length` (a rule a few pixels thick is one)."""
  hit = np.flatnonzero(prof > frac * length)
  if not len(hit):
    return []
  return [int(x.mean()) for x in np.split(hit, np.flatnonzero(np.diff(hit) > join) + 1)]


def _extent(m: np.ndarray, p: int, axis: int) -> tuple[int, int]:
  band = m[max(0, p - 2):p + 3, :] if axis == 0 else m[:, max(0, p - 2):p + 3].T
  idx = np.flatnonzero(band.max(axis=0) > 0)
  return (int(idx[0]), int(idx[-1])) if len(idx) else (0, 0)


def table_box(h: np.ndarray, v: np.ndarray) -> Optional[tuple[int, int, int, int, list[int]]]:
  """(x0, x1, y0, y1, the column lines inside): where the rules run. None: no table of rules."""
  hs = segs((h > 0).sum(axis=1), h.shape[1], 0.25)
  vs = segs((v > 0).sum(axis=0), v.shape[0], 0.2)
  if len(hs) < 3 or len(vs) < 3:
    return None
  he = [_extent(h, y, 0) for y in hs]
  ve = [_extent(v, x, 1) for x in vs]
  x0, x1 = int(np.median([e[0] for e in he])), int(np.median([e[1] for e in he]))
  # the table's height: the reach of the long column rules (a column short of the bottom, by a stamp, a fold or a
  # bent page, does not cut the rows below it off)
  lens = [e[1] - e[0] for e in ve]
  long_ = [e for e in ve if e[1] - e[0] >= 0.5 * float(np.median(lens))]
  y0, y1 = min(e[0] for e in long_), max(e[1] for e in long_)
  vs = [x for x, e in zip(vs, ve) if x0 - 15 <= x <= x1 + 15 and e[1] - e[0] > 0.5 * (y1 - y0)]
  return x0, x1, y0, y1, vs


Chain = tuple[list[float], list[float]]  # a horizontal rule followed across the page: its xs and ys


def chains(h: np.ndarray, x0: int, x1: int, k: int = 8) -> list[Chain]:
  """The horizontal rules, each followed across `k` stripes of the table and linked stripe to stripe, so a bent rule
  is one chain; top to bottom."""
  w = (x1 - x0) / k
  cols = []
  for i in range(k):
    a, b = int(x0 + i * w), int(x0 + (i + 1) * w)
    if b - a < 10:
      continue
    cols.append(((a + b) / 2, segs((h[:, a:b] > 0).sum(axis=1), b - a, 0.6, join=3)))
  if not cols:
    return []
  m = len(cols) // 2
  mid = sorted(cols[m][1])
  tol = max(4.0, 0.4 * float(np.median(np.diff(mid)))) if len(mid) > 2 else 12.0
  used = [set() for _ in cols]
  out = []
  for j, y in enumerate(cols[m][1]):
    ch = {m: y}
    used[m].add(j)
    for rng in (range(m + 1, len(cols)), range(m - 1, -1, -1)):
      last = y
      for i in rng:
        ys = cols[i][1]
        if not ys:
          continue
        q = int(np.argmin([abs(t - last) for t in ys]))
        if abs(ys[q] - last) <= tol and q not in used[i]:
          ch[i] = ys[q]
          used[i].add(q)
          last = ys[q]
    if len(ch) >= max(2, 0.5 * len(cols)):
      keys = sorted(ch)
      out.append(([cols[i][0] for i in keys], [float(ch[i]) for i in keys]))
  out.sort(key=lambda c: float(np.mean(c[1])))
  return out


def y_at(c: Chain, x: float) -> float:
  return float(np.interp(x, c[0], c[1]))


def regular_rows(ys: list[float], most: float = 2.5) -> tuple[float, Optional[tuple[int, int]]]:
  """The rows of data: the longest run of gaps near the usual row height (the header's tall rows left out), then
  carried on up and down while the gaps are at most `most` rows high (a rule too faint to follow leaves a gap of two
  rows; the rows of totals under the stations come in too). (row height, (first gap, last gap)) or (0, None)."""
  if len(ys) < 3:
    return 0.0, None
  d = np.diff(ys)
  p = float(np.median(np.sort(d)[:max(1, (len(d) + 1) // 2)]) if len(d) > 3 else np.median(d))
  if p <= 0:
    return 0.0, None
  good = (d >= 0.7 * p) & (d <= 1.45 * p)
  best, cur = None, None
  for i, ok in enumerate(good):
    cur = ((cur[0], i) if cur else (i, i)) if ok else None
    if cur and (best is None or cur[1] - cur[0] > best[1] - best[0]):
      best = cur
  if best is None:
    return p, None
  a, b = best
  while b + 1 < len(d) and 0.7 * p <= d[b + 1] <= most * p:
    b += 1
  while a > 0 and 0.7 * p <= d[a - 1] <= most * p:  # and up, over a missing rule, to the header's tall rows
    a -= 1
  return p, (a, b)


def band_rows(gr: "Grid", band: tuple[int, int]) -> int:
  """How many rows a pair of rules holds: one, or more where a rule between them was not found."""
  mid = gr.middle()
  return max(1, round((y_at(gr.rules[band[1]], mid) - y_at(gr.rules[band[0]], mid)) / gr.pitch)) if gr.pitch else 1


@dataclass
class Grid:
  g: np.ndarray  # the upright, straightened image
  angle: float  # the tilt taken out, degrees
  rules: list[Chain] = field(default_factory=list)  # horizontal rules inside the table, top to bottom
  columns: list[int] = field(default_factory=list)  # column lines (straight ones only)
  box: Optional[tuple[int, int, int, int]] = None  # x0, x1, y0, y1
  pitch: float = 0.0  # the usual row height
  run: Optional[tuple[int, int]] = None  # the data rows: rules[run[0]] .. rules[run[1] + 1]

  @property
  def rows(self) -> int:
    return 0 if self.run is None else self.run[1] - self.run[0] + 1

  def middle(self) -> float:
    return (self.box[0] + self.box[1]) / 2 if self.box else self.g.shape[1] / 2


def grid(g: np.ndarray) -> Grid:
  """The grid of an (already turned) image: tilt taken out, then the rules."""
  h, v = masks(g)
  ang = tilt(h)
  if abs(ang) > 0.15:
    m = cv2.getRotationMatrix2D((g.shape[1] / 2, g.shape[0] / 2), ang, 1)
    g = cv2.warpAffine(g, m, (g.shape[1], g.shape[0]), borderValue=255)
    h, v = masks(g)
  else:
    ang = 0.0
  box = table_box(h, v)
  if not box:
    return Grid(g=g, angle=ang)
  x0, x1, y0, y1, cols = box
  rules = [c for c in chains(h, x0, x1) if y0 - 15 <= float(np.mean(c[1])) <= y1 + 15]
  gr = Grid(g=g, angle=ang, rules=rules, columns=cols, box=(x0, x1, y0, y1))
  gr.pitch, gr.run = regular_rows([y_at(c, gr.middle()) for c in rules])
  return gr


def shape(gr: Grid) -> Optional[dict]:
  """What the grid's shape says of the turn: its cells' width over their height (a Form 20's data cells are wider
  than tall, whichever way the page was scanned), and the height of the rows above and below the data rows (the
  header is above)."""
  if gr.run is None or len(gr.columns) < 3:
    return None
  ys = [y_at(c, gr.middle()) for c in gr.rules]
  d = np.diff(ys)
  a, b = gr.run
  return dict(aspect=float(np.median(np.diff(gr.columns))) / gr.pitch, rows=gr.rows,
              above=float(d[:a].sum()) if a > 0 else 0.0, below=float(d[b + 1:].sum()) if b + 1 < len(d) else 0.0)


def orient(g: np.ndarray) -> tuple[list[int], str]:
  """The turns to try, best first, and why: the grid read upright and on its side; the one whose data cells are
  wider than tall (more data rows on a tie) gives the pair of turns, the side the header is on the first of them."""
  fam = {t: shape(grid(turn(g, t))) for t in (0, 90)}
  score = {t: ((s["aspect"] > 1.0) * 2 + s["rows"] / 100) if s and s["rows"] >= 3 else -1.0 for t, s in fam.items()}
  base = max(score, key=score.get)
  s = fam[base]
  if s is None:
    return [0, 180, 90, 270], "no grid"
  if s["above"] > 1.3 * s["below"] + 5:
    first, why = base, "header above"
  elif s["below"] > 1.3 * s["above"] + 5:
    first, why = (base + 180) % 360, "header below"
  else:
    first, why = base, "header unclear"
  other = (first + 180) % 360
  return [first, other] + [t for t in (0, 90, 180, 270) if t not in (first, other)], why


@dataclass
class Strip:
  top: int  # rows of the upright image the strip takes
  bottom: int
  bands: list[tuple[int, int]]  # the rule pairs (indexes into Grid.rules) of its rows, top to bottom
  image: np.ndarray  # the page's whole width: IndicOCR finds the columns


def strips(gr: Grid, rows: int, first: Optional[int] = None, last: Optional[int] = None) -> list[Strip]:
  """The data rows cut into strips of at most `rows` rows (a pair of rules with a rule missing between them counted
  as the rows it holds), each the page's whole width, its top and bottom at its rules' highest and lowest points (a
  bent rule taken whole), a few pixels to spare. `first`, `last`: a part of the data rows only (gap indexes), for a
  strip asked again in halves."""
  if gr.run is None:
    return []
  a = gr.run[0] if first is None else first
  b = gr.run[1] if last is None else last
  out: list[Strip] = []
  bands: list[tuple[int, int]] = []
  held = 0

  def cut() -> None:
    top = max(0, int(min(gr.rules[bands[0][0]][1])) - 4)
    bottom = min(gr.g.shape[0], int(max(gr.rules[bands[-1][1]][1])) + 4)
    out.append(Strip(top=top, bottom=bottom, bands=list(bands), image=gr.g[top:bottom, :]))

  for i in range(a, b + 1):
    k = band_rows(gr, (i, i + 1))
    if bands and held + k > rows:
      cut()
      bands, held = [], 0
    bands.append((i, i + 1))
    held += k
  if bands:
    cut()
  return out


def cell_box(gr: Grid, band: tuple[int, int], x0: float, x1: float) -> tuple[float, float, float, float]:
  """A cell's box on the upright image: from x0 to x1, between its row's rules where they run there."""
  top, bot = gr.rules[band[0]], gr.rules[band[1]]
  return x0, min(y_at(top, x0), y_at(top, x1)), x1, max(y_at(bot, x0), y_at(bot, x1))


@dataclass
class Scan:
  """How the upright image was made from the page as rendered: turned `turn` degrees clockwise, then straightened
  by `angle` degrees about its middle. `back` takes a box on the upright image to the page's pixels."""
  width: int  # the image as rendered (before turning)
  height: int
  turn: int
  angle: float

  def _straight_back(self, x: float, y: float) -> tuple[float, float]:
    w, h = (self.height, self.width) if self.turn in (90, 270) else (self.width, self.height)
    if not self.angle:
      return x, y
    m = cv2.getRotationMatrix2D((w / 2, h / 2), self.angle, 1)
    inv = cv2.invertAffineTransform(m)
    return float(inv[0, 0] * x + inv[0, 1] * y + inv[0, 2]), float(inv[1, 0] * x + inv[1, 1] * y + inv[1, 2])

  def _turn_back(self, x: float, y: float) -> tuple[float, float]:
    w, h = self.width, self.height
    if self.turn == 90:  # clockwise: (x, y) on the page went to (h - 1 - y, x)
      return y, h - 1 - x
    if self.turn == 270:  # anticlockwise: (x, y) went to (y, w - 1 - x)
      return w - 1 - y, x
    if self.turn == 180:
      return w - 1 - x, h - 1 - y
    return x, y

  def back(self, box: tuple[float, float, float, float], sx: float = 1.0, sy: float = 1.0) -> tuple[float, ...]:
    """The box on the page as rendered, scaled by (sx, sy) to the page's own pixels: the corners taken back, their
    bounds."""
    pts = [self._turn_back(*self._straight_back(x, y)) for x in (box[0], box[2]) for y in (box[1], box[3])]
    xs, ys = [p[0] * sx for p in pts], [p[1] * sy for p in pts]
    return min(xs), min(ys), max(xs), max(ys)


def row_has_text(gr: Grid, band: tuple[int, int], least: int = 3) -> bool:
  """Whether a row holds any figures: marks the size of a figure between its two rules (a few pixels clear of
  them), short of the column rules. The gap between a table's last rule and the edge of the scan holds none."""
  x0, x1 = (gr.box[0], gr.box[1]) if gr.box else (0, gr.g.shape[1])
  mid = (x0 + x1) / 2
  top = int(y_at(gr.rules[band[0]], mid)) + 5
  bottom = int(y_at(gr.rules[band[1]], mid)) - 5
  if bottom - top < 6:
    return False
  part = gr.g[top:bottom, int(x0):int(x1)]
  ink = (part < 128).astype(np.uint8)
  n, _, st, _ = cv2.connectedComponentsWithStats(ink, connectivity=8)
  tall = bottom - top - 1  # a column rule crosses the row from top to bottom: not a figure
  marks = sum(1 for k in range(1, n) if 15 <= st[k][4] <= 5000 and 6 <= st[k][3] < tall and st[k][2] < 80)
  return marks >= least
