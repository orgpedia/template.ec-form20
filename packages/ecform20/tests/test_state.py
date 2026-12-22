import pytest

from ecform20.state import (election_of, form_of, load_elections, load_state, make_key, new_election, new_key, parse_key,
                            listed)

STATE_YML = """code: mah
name: Maharashtra
id_prefix: MHF20_
doc_type: mh_form20
elections:
  ge-2024: {house: lok_sabha, body: Lok Sabha, topic: Lok Sabha 2024, counted_on: 2024-06-04, delimitation: mh_2008,
            constituencies: 288, publisher: ceo, names: [LokSabha2024, ls2024]}
  ae-2024: {house: assembly, body: Maharashtra Legislative Assembly, topic: Maharashtra Assembly 2024,
            counted_on: 2024-11-23, delimitation: mh_2008, constituencies: 288, publisher: district}
"""


def repo(tmp_path, text=STATE_YML):
  (tmp_path / "state.yml").write_text(text)
  return tmp_path


def test_keys():
  assert make_key("mah", "ge-2024", "216") == "mah.ge-2024.ac216.form20"
  assert parse_key("mah.ae-2024.ac240-243.form20") == ("mah", "ae-2024", "ac240-243")
  assert election_of("kar.mc-bbmp-2015.w12a.form20") == "mc-bbmp-2015"
  assert form_of("mah.ae-2024.ac210.pslist") == "pslists" and form_of("mah.ae-2024.ac210.form20") == "form20"
  for bad in ("mah.ac2024.ac1.form20", "mah.ge-24.ac1.form20", "MAH.ge-2024.ac1.form20", "mah.ge-2024.ac1.pdf"):
    with pytest.raises(ValueError):
      parse_key(bad)


def test_old_codes_and_keys():
  assert new_election("ls2024") == "ge-2024" and new_election("ac2009") == "ae-2009"
  assert new_election("mc_pune_2017") == "mc-pune-2017" and new_election("ge-2019") == "ge-2019"
  assert new_key("mah.ls2024.ac216.form20") == "mah.ge-2024.ac216.form20"
  assert new_key("mah.ac2024.ac223-v1.form20") == "mah.ae-2024.ac223-v1.form20"
  with pytest.raises(ValueError):
    new_election("2024-06")


def test_state(tmp_path):
  st = load_state(repo(tmp_path))
  assert st.code == "mah" and st.dataset == "Orgpedia/ec-form20" and st.id_prefix == "MHF20_"
  assert st.lfs == tmp_path / "LFS" / "ec-form20"
  assert st.pdf("mah.ge-2024.ac216.form20") == tmp_path / "import/pdfs/mah/form20/ge-2024/mah.ge-2024.ac216.form20.pdf"
  assert st.pdf("mah.ae-2024.ac210.pslist", "en.xlsx") == tmp_path / "import/xlsx/mah/pslists/ae-2024/mah.ae-2024.ac210.pslist.en.xlsx"
  assert st.task("build_doc_") == tmp_path / "flow/form20/build_doc_"
  assert st.export_dir("build_doc_") == tmp_path / "export/form20/build_doc_"
  assert st.govdocs_rel("build_doc_") == "govdocs/mah/form20/build_doc_" and st.index_rel("pslists", "xlsx") == "xlsx/mah/pslists/mah_pslists_index.tsv"
  assert st.elections["ge-2024"].year == 2024 and st.elections["ae-2024"].publisher == "district"


def test_elections_refused():
  with pytest.raises(ValueError):
    load_elections({"ls2024": {"house": "lok_sabha", "body": "x", "topic": "x", "counted_on": "2024-06-04",
                               "delimitation": "x", "constituencies": 1, "publisher": "ceo"}})
  with pytest.raises(ValueError):  # counted in another year
    load_elections({"ge-2024": {"house": "lok_sabha", "body": "x", "topic": "x", "counted_on": "2019-05-23",
                                "delimitation": "x", "constituencies": 1, "publisher": "ceo"}})


def test_listed(tmp_path):
  r = repo(tmp_path)
  (r / "import").mkdir()
  (r / "import/pdfs.txt").write_text("# a list\nmah/form20/ge-2024/mah.ge-2024.ac216.form20\n\n")
  assert listed(r) == [("mah", "ge-2024", "mah.ge-2024.ac216.form20")]
  (r / "import/pdfs.txt").write_text("mah/form20/ae-2024/mah.ge-2024.ac216.form20\n")
  with pytest.raises(ValueError):
    listed(r)


def test_migrate_names():
  from ecform20.migrate import key_in
  assert key_in("output/mah.ls2024.ac216.form20.pdf.status.json") == "output/mah.ge-2024.ac216.form20.pdf.status.json"
  assert key_in("mah.ac2024.ac223-v1.form20 and mah.ac2024.ac240-243.form20") == \
    "mah.ae-2024.ac223-v1.form20 and mah.ae-2024.ac240-243.form20"
  assert key_in("mah.ge-2024.ac1.form20") == "mah.ge-2024.ac1.form20"


def test_partitions_and_kinds(tmp_path):
  from ecform20.state import election_year, kind_of
  for k in ("tn.ab-2019.ac12.form20", "tel.gb-2015.pc3.form20", "cg.ab-unknown.p1.form20",
            "tn.rev-2024-10-29.ac1.pslist", "sk.rev-2025-01-10-final.ac2.pslist", "mp.counts-2009-2027.p3.pslist",
            "dl.rev-current.ac1.pslist", "guj.ae-2022.ac182.form20"):
    parse_key(k)
  assert election_year("rev-2024-10-29") == 2024 and election_year("ab-unknown") == 0
  assert kind_of("x.pslist.csv") == "csv" and kind_of("en.xlsx") == "xlsx" and kind_of("xls") == "xls"
  st = load_state(repo(tmp_path))
  assert st.pdf("mah.rev-2024-10-29.ac1.pslist", "csv").as_posix().endswith(
    "import/csv/mah/pslists/rev-2024-10-29/mah.rev-2024-10-29.ac1.pslist.csv")
  e = load_elections({"ab-2019": {}, "ge-2024": {"counted_on": "2024-06-04"}})
  assert e["ab-2019"].house == "assembly" and e["ab-2019"].record_date == "2019-01-01"
  assert e["ge-2024"].house == "lok_sabha" and e["ge-2024"].record_date == "2024-06-04"
