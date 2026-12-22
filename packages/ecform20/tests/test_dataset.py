"""The zips on the dataset, push, pull and import, with the dataset faked by a folder."""

import os
import zipfile
from pathlib import Path

from docflow.util.dataset import read_index, sha1_b32

from ecform20 import dataset, importer, pull
from ecform20.state import load_state

from test_state import STATE_YML

K1, K2, K3 = "mah.ge-2024.ac1.form20", "mah.ge-2024.ac2.form20", "mah.ae-2024.ac1.form20"


def repo(tmp_path: Path) -> Path:
  tmp_path.mkdir(parents=True, exist_ok=True)
  (tmp_path / "state.yml").write_text(STATE_YML)
  (tmp_path / "flow/form20/build_doc_/src").mkdir(parents=True)
  (tmp_path / "flow/form20/build_doc_/src/flow.yml").write_text("steps: []\n")
  (tmp_path / "flow/form20/build_doc_/output").mkdir()
  for k, body in ((K1, b"%PDF one"), (K2, b"%PDF two"), (K3, b"%PDF three")):
    p = tmp_path / "import/pdfs/mah/form20" / k.split(".")[1] / f"{k}.pdf"
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(body)
  return tmp_path


def test_zip_same_bytes(tmp_path):
  z = tmp_path / "a.zip"
  assert dataset.write_zip(z, {"b": b"2", "a": b"1"})
  first = z.read_bytes()
  assert not dataset.write_zip(z, {"a": b"1", "b": b"2"}) and z.read_bytes() == first
  with zipfile.ZipFile(z) as f:
    assert f.namelist() == ["a", "b"] and f.getinfo("a").date_time == dataset.FIXED


def test_key_of():
  assert dataset.key_of(f"{K1}.pdf") == K1 == dataset.key_of(f"{K1}.pdf.govdoc.json.zst")
  assert dataset.key_of(f"ge-2024/{K1}.govdoc.json.zst") == K1
  assert dataset.key_of("mah.ae-2024.ac210.pslist.en.xlsx") == "mah.ae-2024.ac210.pslist"


def test_push_sources_and_govdocs(tmp_path):
  st = load_state(repo(tmp_path))
  w, n = dataset.pack_pdfs(st)
  assert (w, n) == (2, 3)
  out = st.lfs / "pdfs/mah/form20"
  assert sorted(p.name for p in out.glob("*.zip")) == ["ae-2024.zip", "ge-2024.zip"]
  assert (st.lfs / st.files_rel()).read_text().split() == [f"ae-2024/{K3}.pdf", f"ge-2024/{K1}.pdf", f"ge-2024/{K2}.pdf"]
  idx = {m.member: m for m in read_index(st.lfs / st.index_rel())}
  assert idx[f"{K2}.pdf"].zip == "pdfs/mah/form20/ge-2024.zip" and idx[f"{K2}.pdf"].sha1 == sha1_b32(b"%PDF two")
  data = (out / "ge-2024.zip").read_bytes()
  m = idx[f"{K2}.pdf"]
  assert data[m.start:m.end + 1] == b"%PDF two"
  assert dataset.pack_pdfs(st) == (0, 0)  # nothing changed: nothing written
  # GovDoc files, a zip an election; one pruned leaves its zip
  ex = st.export_dir("build_doc_")
  ex.mkdir(parents=True)
  for k in (K1, K3):
    (ex / f"{k}.pdf.govdoc.json.zst").write_bytes(k.encode())
    (st.task("build_doc_") / "output" / f"{k}.pdf.status.json").write_text("{}")
  assert dataset.pack_govdocs(st, "build_doc_") == (2, 2)
  (st.task("build_doc_") / "output" / f"{K3}.pdf.status.json").unlink()
  (ex / f"{K3}.pdf.govdoc.json.zst").unlink()
  dataset.pack_govdocs(st, "build_doc_")
  g = st.lfs / "govdocs/mah/form20/build_doc_"
  assert [p.name for p in g.glob("*.zip")] == ["ge-2024.zip"]
  assert (g / "mah_build_doc__files.txt").read_text() == f"ge-2024/{K1}.pdf.govdoc.json.zst\n"


def test_responses_by_month_once(tmp_path):
  st = load_state(repo(tmp_path))
  r = st.export_dir("build_doc_") / "responses/ab"
  r.mkdir(parents=True)
  p = r / "abc.json"
  p.write_text("{}")
  t = 1765000000  # December 2025
  os.utime(p, (t, t))
  assert dataset.pack_responses(st, "build_doc_") == (1, 1)
  assert dataset.pack_responses(st, "build_doc_") == (0, 0)
  zp = st.lfs / "responses/mah/form20/build_doc_/2025-12.zip"
  with zipfile.ZipFile(zp) as z:
    assert z.namelist() == ["ab/abc.json"] and z.getinfo("ab/abc.json").compress_type == zipfile.ZIP_DEFLATED


def test_pull_and_import(tmp_path):
  """A fresh clone: the dataset (a pushed repo's LFS/) read by range and by whole zips, then imported."""
  pushed = load_state(repo(tmp_path / "a"))
  pushed.pdf("mah.ge-2024.ac3.form20").write_bytes(b"%PDF a larger third Form")
  dataset.pack_pdfs(pushed)
  fresh = tmp_path / "b"
  (fresh / "import").mkdir(parents=True)
  (fresh / "state.yml").write_text(STATE_YML)
  (fresh / "import/pdfs.txt").write_text(f"mah/form20/ge-2024/{K1}\nmah/form20/ae-2024/{K3}\n")
  st = load_state(fresh)
  for f in (st.index_rel(), st.files_rel()):
    (st.lfs / f).parent.mkdir(parents=True, exist_ok=True)
    (st.lfs / f).write_bytes((pushed.lfs / f).read_bytes())

  def get(s, path, rev):
    (s.lfs / path).parent.mkdir(parents=True, exist_ok=True)
    (s.lfs / path).write_bytes((pushed.lfs / path).read_bytes())
    return s.lfs / path

  def ranged(repo_, rev, m, token):
    data = (pushed.lfs / m.zip).read_bytes()[m.start:m.end + 1]
    assert sha1_b32(data) == m.sha1
    return data

  c = pull.pull_pdfs(st, "rev", get=get, ranged=ranged)
  # ge-2024: one of two wanted (under half the zip's bytes): by range; ae-2024: its one source, the whole zip
  assert c["fetched by range"] == 1 and c["fetched in whole zips"] == 1
  assert pull.pull_pdfs(st, "rev", get=get, ranged=ranged)["here"] == 2
  got = importer.import_pdfs(st)
  assert got["taken out"] == 2 and st.pdf(K1).read_bytes() == b"%PDF one" and st.pdf(K3).read_bytes() == b"%PDF three"
  assert importer.import_pdfs(st)["here"] == 2


def test_import_duplicates(tmp_path):
  pushed = load_state(repo(tmp_path / "a"))
  dup = pushed.pdf("mah.ge-2024.ac9.form20")
  dup.write_bytes(b"%PDF one")
  dataset.pack_pdfs(pushed)
  (pushed.imported / "pdfs.txt").write_text(f"mah/form20/ge-2024/{K1}\nmah/form20/ge-2024/mah.ge-2024.ac9.form20\n")
  for p in pushed.imported.glob("pdfs/mah/form20/*/*.pdf"):
    p.unlink()
  c = importer.import_pdfs(pushed)
  assert c["duplicates"] == 1 and c["taken out"] == 1
  assert (pushed.imported / "src/duplicates.txt").read_text() == f"mah.ge-2024.ac9.form20\t{K1}\n"
  assert "# mah/form20/ge-2024/mah.ge-2024.ac9.form20" in (pushed.imported / "pdfs.txt").read_text()


def test_pslists_round_trip(tmp_path):
  """A list of polling stations (.en.xlsx) packed in its own domain and taken out under its own name."""
  pushed = load_state(repo(tmp_path / "a"))
  key = "mah.ae-2024.ac210.pslist"
  src = pushed.pdf(key, "en.xlsx")
  src.parent.mkdir(parents=True)
  src.write_bytes(b"PK list")
  assert dataset.forms(pushed) == [("pdfs", "form20"), ("xlsx", "pslists")]
  assert dataset.pack_pdfs(pushed, "pslists", "xlsx") == (1, 1)
  assert (pushed.lfs / "xlsx/mah/pslists/mah_pslists_files.txt").read_text() == f"ae-2024/{key}.en.xlsx\n"
  src.unlink()
  (pushed.imported / "pdfs.txt").write_text(f"mah/pslists/ae-2024/{key}\n")
  assert importer.import_pdfs(pushed)["taken out"] == 1
  assert src.read_bytes() == b"PK list" and not pushed.pdf(key).exists()
