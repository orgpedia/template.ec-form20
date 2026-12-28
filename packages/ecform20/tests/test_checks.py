"""The three checks (ecform20/checks.py) on rows as real Forms have them."""

from ecform20.checks import (Row, alike, judge, layout_of, numbered, numbering, pair, skipped, sort_rows, split,
                             total_apart, whose)


def rows(*texts):
  return [Row("r5.b1", i, 1, [str(x) for x in t]) for i, t in enumerate(texts)]


def stations(n=6):
  """n stations: serial, three candidates, valid votes, rejected, NOTA, total."""
  out = []
  for i in range(1, n + 1):
    v = [100 + i, 50 + 2 * i, 7 + i % 3]
    out.append([i, *v, sum(v), 0, i, sum(v) + i])
  return out


def test_the_candidates_are_the_run_before_the_valid_votes():
  rs = rows(*stations())
  assert layout_of(rs)[8][:2] == (1, 4)


def test_a_postal_row_is_not_a_station_whatever_its_words():
  st = stations(60)
  total = [sum(c) for c in zip(*(s[1:] for s in st))]  # more votes than a station can have
  postal = [5, 3, 0, 8, 1, 0, 9]
  rs = rows(*st, ["Total", *total], ["", *postal], ["Gtotal", *[a + b for a, b in zip(total, postal)]])
  sort_rows(rs, layout_of(rs))
  assert [r.kind for r in rs[-3:]] == ["total", "postal", "total"]
  assert [r.kind for r in rs[:-3]] == ["station"] * 60


def test_an_auxiliary_station_run_into_its_number_is_a_station():
  st = stations()
  st[3] = ["", *st[3][1:]]
  rs = rows(*st)
  rs[3].texts[0] = "127103A"
  rs[3].words = "127103A"
  sort_rows(rs, layout_of(rs))
  assert rs[3].kind == "station" and numbered(rs[3])


def test_a_station_read_twice_counts_once():
  st = stations()
  rs = rows(*st, st[2])
  sort_rows(rs, layout_of(rs))
  assert rs[-1].kind == "repeat"


def test_the_last_station_under_the_word_total():
  st = stations()
  st[5][0] = "TOTAL 6"
  rs = rows(*st)
  sort_rows(rs, layout_of(rs))
  assert rs[5].kind == "station"


def test_rows_numbering_the_columns():
  assert numbering([1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 14, 15, 16, 17, 18])
  assert numbering([1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 20, 21, 13, 22, 23])
  assert not numbering([1, 1, 2, 0, 626, 4, 0, 0, 632])


def test_two_stations_read_as_one_row():
  got = split(["33 34", "Govt High", "191 249", "290 563", "17 13", "0 0", "498 825", ""])
  assert [r[2:7] for r in got] == [["191", "290", "17", "0", "498"], ["249", "563", "13", "0", "825"]]
  assert split(["1 262", "10", "289", "45", "606"]) == [["1 262", "10", "289", "45", "606"]]


def test_a_footer_or_a_name_run_into_a_number():
  lay = (1, 4, 1.0)
  assert Row("b", 0, 1, ["97", "Page 1 72", "145", "2", "219"]).mended(lay) == ([72, 145, 2], 219)
  assert Row("b", 0, 1, ["1", "PA 514", "DOD 4", "R 1", "519"]).mended(lay) == ([514, 4, 1], 519)
  assert Row("b", 0, 1, ["1", "1 262", "10", "9", "281"]).mended(lay) == ([262, 10, 9], 281)
  assert Row("b", 0, 1, ["1", "Page 1 72", "145", "2", "500"]).mended(lay) is None  # only when the row adds up


def test_a_row_with_a_cell_too_few():
  r = Row("b", 0, 1, ["1", "5", "6", "0", "11", "0", "11", ""])
  assert r.shifted((1, 5, 1.0)) == ([5, 6, 0, 0], 11)


def test_station_numbers_skipped():
  st = [s for s in stations(30) if s[0] not in (9, 20)]
  assert [g["number"] for g in skipped(rows(*st))] == [9, 20]


OFF = {"machine": True, "nota": 21, "name": "X", "candidates": [
  {"name": "RAMESH KUMAR", "party": "A", "votes": 700}, {"name": "SITA DEVI", "party": "B", "votes": 300},
  {"name": "ABDUL KHAN", "party": "C", "votes": 40}]}


def form(sums, printed=None, unit="ac1", **more):
  n = len(sums)
  return {"file": "x", "election": "ge-2019", "unit": unit, "stations": 10, "stations_ok": 10, "stations_bad": 0,
          "stations_unread": 0, "no_total": 0, "repeated": 0, "shifted": 0, "candidates": n, "sums": sums,
          "names": ["Sita Devi", "Ramesh Kumar", "Khan Abdul", ""][:n], "print": printed, "post": None} | more


def test_all_three_pass():
  f = judge(form([300, 700, 40], [300, 700, 40]), OFF)
  assert (f["rows"], f["totals"], f["official"], f["cause"]) == ("pass", "pass", "pass", "")
  assert [c["party"] for c in f["table"]] == ["B", "A", "C"]


def test_a_station_missed():
  f = judge(form([290, 680, 40], [300, 700, 40]), OFF)
  assert (f["totals"], f["official"], f["cause"]) == ("fail", "fail", "rows_missed")


def test_nota_among_the_candidates():
  assert judge(form([300, 700, 40, 21]), OFF)["official"] == "pass"


def test_the_only_total_has_the_postal_votes_in_it():
  f = judge(form([300, 700, 40], [302, 705, 40]), OFF)
  assert (f["totals"], f["totals_why"], f["official"], f["cause"]) == ("cannot", "total_with_postal", "pass", "")


def test_the_form_and_the_commission_differ():
  assert judge(form([300, 701, 40], [300, 701, 40]), OFF)["cause"] == "form_differs"


def test_no_official_figure_is_not_a_failure():
  f = judge(form([300, 700, 40], [300, 700, 40]), None)
  assert (f["official"], f["official_why"], f["cause"]) == ("cannot", "no_official_figure", "")


def test_another_constituencys_form():
  other = {"ac2": {"candidates": [{"votes": v} for v in (900, 800, 55)]}}
  f = judge(form([800, 900, 55], [800, 900, 55]), OFF, other)
  assert (f["cause"], f["matches"]) == ("other_constituency", "ac2")
  assert whose([1, 2, 3], other) == ""


def test_equal_votes_are_told_apart_by_name():
  eci = [{"name": "RAMESH KUMAR", "votes": 5}, {"name": "SITA DEVI", "votes": 5}]
  assert pair([5, 5], ["Sita Devi", "Ramesh Kumar"], eci) == [1, 0]
  assert alike("KUMAR RAMESH", "Ramesh Kumar") == 1


def test_columns_of_rejected_votes_beside_the_candidates():
  assert judge(form([300, 700, 40, 0], [300, 700, 40, 0], names=["a", "b", "c", "No. of rejected votes"]),
               OFF)["official"] == "pass"


def test_a_running_total_is_not_the_forms():
  f = judge(form([300, 700, 40], [290, 650, 38]), OFF)
  assert (f["totals"], f["totals_why"], f["official"], f["cause"]) == ("cannot", "partial_total", "pass", "")


def test_a_form_by_round_of_counting():
  f = judge(form([], by_round=True), OFF)
  assert (f["rows"], f["rows_why"], f["official"]) == ("cannot", "by_round", "cannot")


def test_a_chance_match_does_not_pair_two_candidates():
  # a station missed: our 126 is one candidate's, but another's official votes
  eci = [{"name": n, "votes": v} for n, v in (("AAA BBB", 5000), ("GOVINDA REDDY", 126), ("RAMAKRISHNA", 133))]
  assert pair([4800, 123, 126], ["Aaa Bbb", "Govinda Reddy", "Ramakrishna"], eci, [5000, 126, 133]) == [0, 1, 2]
  assert pair([4800, 123, 126], ["Aaa Bbb", "Govinda Reddy", "Ramakrishna"], eci) == [0, 1, 2]


def test_nota_between_the_candidates_and_the_total():
  st = [[i, 80 + i, 40, 7, 4, 127 + i, 0, 127 + i] for i in range(1, 12)]  # serial, three, NOTA, valid, rejected, total
  got = total_apart(rows(*st))
  assert got[0].texts == ["1", "81", "40", "7", "128", "4", "0", "128"]
  assert layout_of(got)[8][:2] == (1, 4)


def test_each_is_in_order_and_over_several_pools(monkeypatch):
  monkeypatch.setenv("JOBS", "2")
  from ecform20 import checks
  assert list(checks.each(abs, list(range(-7, 0)), at_once=3)) == [7, 6, 5, 4, 3, 2, 1]
