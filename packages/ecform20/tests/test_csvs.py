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
  monkeypatch.setattr(csvs, "ProcessPoolExecutor", Pool)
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


class Pool:
  def __init__(self, **_):
    pass

  def __enter__(self):
    return self

  def __exit__(self, *_):
    return False

  def map(self, fn, files, chunksize=1):
    return [form()]
