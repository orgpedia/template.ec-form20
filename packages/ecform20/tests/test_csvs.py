"""csvs.py: a constituency's columns, and the files an election makes."""

import csv
import gzip

from ecform20 import booths, csvs


def form(**more):
  f = {"file": "xx.ge-2019.ac7.form20", "election": "ge-2019", "unit": "ac7", "by_round": False, "candidates": 3, "stations": 2,
       "stations_ok": 1, "stations_unread": 0, "names": ["A Rao", "", ""], "sums": [30, 12, 0],
       "station_rows": [(["1", "7/1"], 1, [10, 5, 0], 15, 0), (["2", "7/2A"], 1, [20, 7, 0], 28, 0)],
       "table": [{"name": "A RAO", "party": "XYZ", "eci": 30, "ours": 30}, {"name": "", "party": "", "eci": None, "ours": 12},
                 {"name": "", "party": "", "eci": None, "ours": 0}],
       "name": "Somewhere", "official": "fail", "official_why": "", "cause": "misread_number", "ours": 42, "eci": 43}
  f.update(more)
  return f


def test_headings_name_the_known_and_leave_out_the_empty():
  assert csvs.headings(form()) == [(0, "A RAO", "XYZ"), (1, "candidate_2", "")]


def test_an_election(tmp_path, monkeypatch):
  monkeypatch.setenv("JOBS", "1")
  monkeypatch.setattr(booths, "settled", lambda forms, off, code, pdfs: [form(), form(unit="ac8", station_rows=[], stations=0)])
  monkeypatch.setattr(csvs, "each", lambda work, files: [form()])
  (tmp_path / "csv" / "ge-2019").mkdir(parents=True)
  (tmp_path / "csv" / "ge-2019" / "xx.ge-2019.ac9.csv").write_text("gone\n")
  line = csvs.election(tmp_path, "xx", "ge-2019", [None], {}, tmp_path / "csv", None)
  assert line["stations"] == 2 and line["constituencies"] == 2
  rows = list(csv.reader((tmp_path / "csv/ge-2019/xx.ge-2019.ac7.csv").open()))
  assert rows[0] == ["row", "station", "station_as_printed", "page", "A RAO (XYZ)", "candidate_2", "valid_votes", "adds_up", "check"]
  assert rows[2][:2] == ["2", "2"] and rows[2][-3:] == ["28", "0", rows[1][-1]]
  assert not (tmp_path / "csv/ge-2019/xx.ge-2019.ac9.csv").exists()
  long = gzip.open(tmp_path / "csv/ge-2019/xx.ge-2019.votes.csv.gz", "rt").read().splitlines()
  assert len(long) == 1 + 4
  assert len((tmp_path / "csv/ge-2019/summary.csv").read_text().splitlines()) == 3


def test_the_forms_of_2014_that_are_not_pdfs(tmp_path):
  assert booths.not_pdfs(tmp_path, "jh") is None and booths.not_pdfs(tmp_path, "ka") is None
  d = tmp_path / "import/html/jh/form20/ge-2014"
  d.mkdir(parents=True)
  page = "<table>" + "".join(f"<tr>{''.join(f'<td>{c}</td>' for c in r)}</tr>" for r in
                             [["Sl", "Station", "A", "B", "Total"], ["1", "1", "10", "5", "15"], ["2", "2", "7", "3", "10"]]) + "</table>"
  for ac in (10, 2):
    (d / f"jh.ge-2014.ac{ac}.form20.html").write_text(page)
  assert booths.not_pdfs(tmp_path, "jh") == d
  assert [f["unit"] for f in booths.web_pages(d, "jh", {})] == ["ac2", "ac10"]
