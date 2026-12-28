"""take_downloads: a state's downloads laid out in import/ (units, partitions, kinds, the lists' files)."""

import json

from ecform20.imp import take_downloads

STATE = """code: tn
name: Tamil Nadu
elections:
  ae-2021: {topic: Tamil Nadu Assembly 2021}
  ab-2019: {topic: Tamil Nadu Assembly by-elections 2019}
"""
HEAD = "category,election,year,url,ac_no,ac_name,pc_no,link_text,page,path,status,bytes,error\n"


def data(tmp_path):
  d = tmp_path / "data_ec_form20/tnform20/data"
  (d / "form20/assembly/2021").mkdir(parents=True)
  (d / "form20/assembly/2021/AC001_X.pdf").write_bytes(b"%PDF one")
  (d / "form20/assembly/2021/AC001_X_2.pdf").write_bytes(b"%PDF two")
  (d / "form20/assembly_bye/2019").mkdir(parents=True)
  (d / "form20/assembly_bye/2019/Part_II.pdf").write_bytes(b"%PDF part")
  (d / "form20/assembly/2021/AC002.xls").write_bytes(b"\xd0\xcf\x11\xe0 sheet")
  (d / "manifest.csv").write_text(HEAD + "".join([
    "form20,assembly,2021,http://s/AC001.pdf,1,X,,1. X,http://s/p,form20/assembly/2021/AC001_X.pdf,exists,8,\n",
    "form20,assembly,2021,http://s/AC001b.pdf,1,X,,1. X,http://s/p,form20/assembly/2021/AC001_X_2.pdf,exists,8,\n",
    "form20,assembly,2021,http://s/AC002.xls,2,Y,,2. Y,http://s/p,form20/assembly/2021/AC002.xls,exists,8,\n",
    "form20,assembly,2021,http://s/AC003.pdf,3,Z,,3. Z,http://s/p,form20/assembly/2021/AC003.pdf,failed,,404\n",
    "form20,assembly_bye,2019,http://s/Part_II.pdf,,,4,Part II,http://s/b,form20/assembly_bye/2019/Part_II.pdf,exists,9,\n",
    "voter_turnout,assembly,2021,http://s/t.pdf,,,,,http://s/t,voter_turnout/t.pdf,exists,1,\n"]))
  ps = d / "polling_stations/revision/2024-10-29"
  (ps / "pdf").mkdir(parents=True)
  (ps / "source.txt").write_text("List of Polling Stations as on 29/10/2024\nhttp://s/ps\nread 2026-12-20\n")
  (ps / "AC001_X.csv").write_text("ps_no,ps_name\n1,School\n")
  (ps / "pdf/AC001_X.pdf").write_bytes(b"%PDF list")
  (ps / "pdf/D01_District.pdf").write_bytes(b"%PDF district")
  (ps / "polling_stations.csv").write_text("combined\n")
  (ps / "AC002_Y.csv.part").write_text("half")
  return d


def test_take_downloads(tmp_path):
  repo = tmp_path / "tn-form20"
  (repo / "import/config").mkdir(parents=True)
  (repo / "state.yml").write_text(STATE)
  c = take_downloads.run(repo, data(tmp_path), "copy", hash_=True)
  imp = repo / "import"
  assert (imp / "pdfs/tn/form20/ae-2021/tn.ae-2021.ac1.form20.pdf").read_bytes() == b"%PDF one"
  assert (imp / "pdfs/tn/form20/ae-2021/tn.ae-2021.ac1-2.form20.pdf").read_bytes() == b"%PDF two"
  assert (imp / "xls/tn/form20/ae-2021/tn.ae-2021.ac2.form20.xls").exists()   # the kind from the file's bytes
  assert (imp / "pdfs/tn/form20/ab-2019/tn.ab-2019.pc4.form20.pdf").exists()  # only a PC number: pc<n>
  dl = [json.loads(x) for x in (imp / "infos/tn/form20/ae-2021/downloadinfos.jsonl").read_text().splitlines()]
  by = {r["record_key"]: r for r in dl}
  assert by["tn.ae-2021.ac3.form20"]["status"] == "failed" and by["tn.ae-2021.ac1.form20"]["sha1"]
  url = [json.loads(x) for x in (imp / "infos/tn/form20/ae-2021/urlinfos.jsonl").read_text().splitlines()]
  assert {r["record_date"] for r in url} == {"2021-01-01"} and len(url) == 4
  assert c["left out: voter_turnout (not Form 20)"] == 1
  rk = (imp / "config/form20/record_keys.yml").read_text()
  assert "tn.ae-2021.ac1-2.form20" in rk
  # the list: its CSV (read from its PDF) and PDF one key; a district file a serial; combined and .part left out
  part = "rev-2024-10-29"
  assert (imp / f"csv/tn/pslists/{part}/tn.{part}.ac1.pslist.csv").exists()
  assert (imp / f"pdfs/tn/pslists/{part}/tn.{part}.ac1.pslist.pdf").exists()
  assert (imp / f"pdfs/tn/pslists/{part}/tn.{part}.p1.pslist.pdf").exists()
  assert not list((imp / "csv/tn/pslists").rglob("*combined*")) and c["unfinished downloads left out (.part)"] == 1
  pdl = {json.loads(x)["record_key"]: json.loads(x)
         for x in (imp / f"infos/tn/pslists/{part}/downloadinfos.jsonl").read_text().splitlines()}
  files = {f["kind"]: f for f in pdl[f"tn.{part}.ac1.pslist"]["files"]}
  assert files["csv"]["made_from"] == "pdf" and pdl[f"tn.{part}.ac1.pslist"]["format"] == "pdf"
  purl = json.loads((imp / f"infos/tn/pslists/{part}/urlinfos.jsonl").read_text().splitlines()[0])
  assert purl["record_date"] == "2024-10-29" and purl["list_title"].startswith("List of Polling Stations")
  # again: nothing new; a key a person renames stays, the old one listed
  rkp = imp / "config/form20/record_keys.yml"
  rkp.write_text(rkp.read_text().replace("tn.ae-2021.ac1-2.form20", "tn.ae-2021.ac1-b.form20"))
  c2 = take_downloads.run(repo, tmp_path / "data_ec_form20/tnform20/data", "copy")
  assert (imp / "pdfs/tn/form20/ae-2021/tn.ae-2021.ac1-b.form20.pdf").exists()
  assert (imp / "logs/take_downloads_stale.txt").read_text() == "tn.ae-2021.ac1-2.form20\n"


def test_again_another_day(tmp_path, monkeypatch):
  """A source that did not change keeps its time (pdfinfo goes by it), its hash added; no year known: its first date stays."""
  repo, d = tmp_path / "tn-form20", data(tmp_path)
  (repo / "import/config").mkdir(parents=True)
  (repo / "state.yml").write_text(STATE)
  m = d / "manifest.csv"
  m.write_text(m.read_text().replace("assembly_bye,2019,", "assembly_bye,,").replace("assembly_bye/2019/", "assembly_bye/unknown/"))
  (d / "form20/assembly_bye/2019").rename(d / "form20/assembly_bye/unknown")
  monkeypatch.setattr(take_downloads, "now_utc", lambda: "2026-12-20T10:00:00Z")
  take_downloads.run(repo, d, "copy")
  monkeypatch.setattr(take_downloads, "now_utc", lambda: "2026-12-28T10:00:00Z")
  take_downloads.run(repo, d, "copy", hash_=True)
  infos = repo / "import/infos/tn/form20"
  r = json.loads((infos / "ae-2021/downloadinfos.jsonl").read_text().splitlines()[0])
  assert r["updated_at_utc"] == "2026-12-20T10:00:00Z" and r["sha1"]
  assert json.loads((infos / "ab-unknown/urlinfos.jsonl").read_text())["record_date"] == "2026-12-20"
