"""scangrid.py and scan.py on drawn pages: a ruled table, its turn found, its rows cut into strips, a box taken back
onto the page, and IndicOCR's HTML read into rows."""

import cv2
import numpy as np
import pytest

from ecform20 import scangrid as sg
from ecform20.scan import looped, quality, table_rows


def table_page(rows: int = 30, cols: int = 12, pitch: int = 30, header: int = 120) -> np.ndarray:
  """A landscape page with a ruled table: a tall header row, then `rows` rows `pitch` high, cells wider than tall,
  a number in each cell (ink between the rules, as on a Form)."""
  g = np.full((1700, 2200), 255, np.uint8)
  x0, x1, y0 = 100, 2100, 200
  ys = [y0, y0 + header] + [y0 + header + pitch * (i + 1) for i in range(rows)]
  xs = [int(x0 + (x1 - x0) * k / cols) for k in range(cols + 1)]
  for y in ys:
    cv2.line(g, (x0, y), (x1, y), 0, 2)
  for x in xs:
    cv2.line(g, (x, y0), (x, ys[-1]), 0, 2)
  for r in range(rows):
    for c in range(cols):
      cv2.putText(g, str(10 + r), (xs[c] + 20, ys[r + 1] + 22), cv2.FONT_HERSHEY_SIMPLEX, 0.6, 0, 1)
  return g


def test_grid_finds_the_rows():
  gr = sg.grid(table_page())
  assert gr.rows == 30
  assert abs(gr.pitch - 30) <= 1
  assert len(gr.columns) == 13


@pytest.mark.parametrize("t", [0, 90, 180, 270])
def test_orient_turns_the_page_upright(t):
  g = sg.turn(table_page(), t)  # scanned turned t clockwise: (360 - t) turns it back
  order, why = sg.orient(g)
  assert order[0] == (360 - t) % 360, why


def test_strips_hold_at_most_the_rows_asked():
  gr = sg.grid(table_page())
  ss = sg.strips(gr, 15)
  assert [len(s.bands) for s in ss] == [15, 15]
  assert all(s.image.shape[1] == gr.g.shape[1] for s in ss)  # the page's whole width
  assert ss[0].bottom <= ss[1].top + 10


def test_a_missing_rule_counts_as_two_rows():
  g = table_page()
  y = 200 + 120 + 30 * 10  # the rule under the tenth row, rubbed out
  g[y - 2:y + 3, :] = 255
  gr = sg.grid(g)
  assert sum(sg.band_rows(gr, b) for s in sg.strips(gr, 15) for b in s.bands) == 30


@pytest.mark.parametrize("t", [0, 90, 180, 270])
def test_a_box_goes_back_onto_the_page(t):
  h, w = 1700, 2200
  page = np.zeros((h, w), np.uint8)
  page[300:340, 500:620] = 255  # a box on the page as rendered
  up = sg.turn(page, t)
  ys, xs = np.nonzero(up)
  box = (xs.min(), ys.min(), xs.max(), ys.max())
  back = sg.Scan(width=w, height=h, turn=t, angle=0.0).back(box)
  assert back == pytest.approx((500, 300, 619, 339), abs=1)


def test_a_box_goes_back_through_the_tilt():
  scan = sg.Scan(width=2200, height=1700, turn=0, angle=1.5)
  m = cv2.getRotationMatrix2D((1100, 850), 1.5, 1)
  x, y = m @ np.array([800, 600, 1])  # a point on the page, where the straightened image has it
  b = scan.back((x, y, x, y))
  assert b[0] == pytest.approx(800, abs=0.5) and b[1] == pytest.approx(600, abs=0.5)


def test_table_rows_keep_columns_under_a_spanning_cell():
  doc = {"blocks": [{"type": "Text", "text": "Page 4"},
                    {"type": "Table", "text": "<table><tr><td colspan=\"2\">Total</td><td>10</td></tr>"
                                              "<tr><td>1</td><td>1</td><td>4</td></tr><tr><td></td></tr></table>"}]}
  assert table_rows(doc) == [["Total", "", "10"], ["1", "1", "4"]]


def test_looped():
  assert looped(["5", "5", "2", "2", "2", "2", "2", "2", "2", "2"], 8)
  assert not looped(["5", "0", "0", "0", "0", "0", "0", "0", "0", "0"], 8)


def test_quality_by_sums_or_serials():
  rows = [[str(i), str(i), "3", "4", "7", "0", "7"] for i in range(1, 6)]
  assert quality(rows) == 1.0
  assert quality([["x", "y", "1", "2", "9"]] * 4) == 0.0


def test_even_out_splits_a_cell_holding_two_numbers_and_cuts_a_loop():
  from ecform20.scan import even_out
  rows = [["1", "1", "5", "7", "12"], ["2", "2", "3", "4", "7"], ["3 3", "6", "1", "7"],
          ["4", "4"] + ["0"] * 20, ["5", "5", "2", "2", "4"]]
  out, cut, split = even_out(rows, 8)
  assert out[2] == ["3", "3", "6", "1", "7"] and split == 1
  assert cut == [3] and len(out[3]) == 5


def test_a_row_read_in_two_strips_is_known_by_its_last_cells():
  from ecform20.scan import _same_row
  assert _same_row(["12", "12", "3", "4"], ["12", "12", "3"])
  assert _same_row(["", "", "8", "1004", "0", "1", "1005", "0"],
                   ["216", "216", "362", "8", "1004", "0", "1", "1005", "0"])
  assert not _same_row(["12", "12", "3", "4"], ["13", "13", "3", "4"])


def test_header_rows_keep_the_table_and_the_title():
  from ecform20.scan import header_rows
  doc = {"blocks": [{"type": "Text", "text": "**FORM 20** Name of Assembly - 210-Kothrud", "bbox_xyxy": [10, 5, 900, 40]},
                    {"type": "Table", "bbox_xyxy": [0, 50, 1000, 150],
                     "text": "<table><tr><th>Sr. No.</th><th colspan=\"2\">Candidates</th></tr>"
                             "<tr><td></td><td>A. Patil</td><td>B. Shinde</td></tr></table>"}]}
  table, text = header_rows(doc, 1000, 160)
  assert text == [(["FORM 20 Name of Assembly - 210-Kothrud"], [(10, 5, 900, 40)])]
  assert [r[0] for r in table] == [["Sr. No.", "Candidates", ""], ["", "A. Patil", "B. Shinde"]]
  assert table[1][1][2] == pytest.approx((1000 * 2 / 3, 100, 1000, 150))


def test_header_image_is_above_the_data_rows():
  from ecform20.scan import header_image
  gr = sg.grid(table_page())
  img = header_image(gr)
  assert img is not None and 200 + 120 <= img.shape[0] <= 200 + 120 + 10


def test_a_row_with_figures_has_text_and_the_foot_of_the_table_has_none():
  g = table_page(rows=12)
  gr = sg.grid(g)
  assert sg.row_has_text(gr, (gr.run[0], gr.run[0] + 1))
  last = (gr.run[1], gr.run[1] + 1)
  y0, y1 = int(sg.y_at(gr.rules[last[0]], 1100)) + 3, int(sg.y_at(gr.rules[last[1]], 1100)) - 3
  g2 = gr.g.copy()
  for x in range(0, g2.shape[1]):  # the row's figures rubbed out, its column rules left
    if not (g2[y0:y1, x] < 128).all():
      g2[y0:y1, x] = 255
  gr.g = g2
  assert not sg.row_has_text(gr, last)


def test_a_box_past_the_page_edge_is_kept_on_the_page():
  from ecform20.scan import _clamp
  assert _clamp((-30.0, 3583.0, -1.2, 3723.0), 2550, 3300) == (0, 3299, 1, 3300)
  assert _clamp((10.0, 20.0, 40.0, 50.0), 2550, 3300) == (10, 20, 40, 50)
  assert _clamp((2540.0, 5.0, 2600.0, 9.0), 2550, 3300) == (2540, 5, 2550, 9)


def test_a_word_is_kept_as_govdoc_keeps_text():
  """IndicOCR writes ड़ as one character (U+095C); NFC, and so GovDoc, as two."""
  from types import SimpleNamespace
  from ecform20.scan import _build
  n = iter(range(100))
  ctx = SimpleNamespace(new_id=lambda k: f"r1.{k}{next(n)}", run_id="r1")
  g = np.full((100, 200), 255, np.uint8)
  scan = sg.Scan(width=200, height=100, turn=0, angle=0.0)
  page = SimpleNamespace(width=g.shape[1], height=g.shape[0])
  words, _, _ = _build(ctx, scan, page, 1.0, 1.0, [(["बरक" + chr(0x095C) + "े 12"], [(0.0, 0.0, 100.0, 20.0)])])
  assert [w.text for w in words] == ["बरक" + chr(0x0921) + chr(0x093C) + "े", "12"]


def test_a_strip_indicocr_refuses_has_no_rows_and_is_not_asked(tmp_path):
  from types import SimpleNamespace
  from ecform20.scan import _ask
  (tmp_path / "src").mkdir()
  (tmp_path / "refused.txt").write_text("k1\n")

  def call(model, request):
    raise AssertionError("asked")

  ctx = SimpleNamespace(root=tmp_path / "src", key=lambda model, request: "k1", call=call)
  ans, key = _ask(ctx, np.full((200, 300), 255, np.uint8), 100)
  assert key == "k1" and table_rows(ans["doc"]) == []
