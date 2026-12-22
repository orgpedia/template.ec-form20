from ecform20.arith import adds_up, num, row_status, squeeze


def test_num():
  assert num("1,234") == 1234 and num("१२३") == 123 and num("Nil") == 0 and num("-") == 0
  assert num("1E+05") is None and num("") is None


def test_rows():
  # serial, station, three candidates, NOTA, valid votes
  assert row_status(["1", "1", "240", "7", "19", "3", "269"]) == "station_ok"
  assert row_status(["1", "1", "240", "7", "19", "3", "275"]) == "station_bad"
  assert row_status(["Total", "", "480", "14", "38", "6", "538"]) == "total_ok"
  assert row_status(["1", "1", "2", "3", "4", "5", "6", "7"]) == "other"  # the row that numbers the columns
  assert adds_up([1, 2, 4]) is False and adds_up([0, 5, 6, 11]) is True


def test_squeeze():
  rows, keep = squeeze([["a", "", "1"], ["b", "", "2"]])
  assert rows == [["a", "1"], ["b", "2"]] and keep == [0, 2]


def test_rows_second_version():
  # a Form with one number column: a running total starting with words is a total, not a station
  progressive = ["Progressive Upto Round 2", "4511", "164", "3824", "277", "15756", "0", "266", "16022"]
  assert row_status(progressive).startswith("station")  # the first version's mistake
  assert row_status(progressive, version=2).startswith("total")
  assert row_status(["15A", "90", "1", "200", "26", "317"], version=2).startswith("station")
  assert row_status(["76(A)", "264", "67", "0", "3", "336"], version=2).startswith("station")
  # some Forms print the station's name first: still a station
  assert row_status(["Bhatepuri", "1", "528", "17", "1", "546"], version=2) == "station_ok"
  # one vote, for one candidate; no votes at all
  one = ["253", "253", "0", "1", "0", "0", "0", "0", "1", "0", "1", "0"]
  assert row_status(one) == "station_bad" and row_status(one, version=2) == "station_ok"
  none = ["218", "218"] + ["0"] * 14
  assert row_status(none, version=2) == "station_ok"
  # a serial and a station's number alike is still no sum
  assert row_status(["7", "7", "x", "y", "z", "w", "q"], version=2) == "other"
  assert not adds_up([7, 7, 3, 9, 4], version=2)


def test_rows_third_version_blank_cells_are_zero():
  from ecform20.arith import row_status
  row = ["1", "Malegaon", "83", "249", "52", "2", "1", "2", "1", "2", "1", "3", "3", "", "2", "2", "3", "2", "2", "4",
         "", "", "", "1", "", "", "", "415"]  # Lok Sabha 2014, 101, station 1: zeros printed blank
  assert row_status(row, version=2) == "station_bad"
  assert row_status(row, version=3) == "station_ok"
  assert row_status(["2", "Varkheda", "10", "", "5", "16"], version=3) == "station_bad"  # short: still not
