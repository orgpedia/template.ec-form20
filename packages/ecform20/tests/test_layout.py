"""The repository made ready for check-in: no machine's paths, no link to a file the dataset lacks, only what is read packed."""

import hashlib
import json

import zstandard

from ecform20 import dataset, layout, unread
from ecform20.state import load_state

from test_dataset import K1, K2, K3, repo

WHY = "indic: deferred to a batch (/Users/someone/orgpedia/ec-form20/mah-form20/flow/form20/build_doc_/batches/deferred.jsonl)"


def task(st, key, status, reason=None, text="{}"):
  """A Form taken in by the flow: its GovDoc file in export/, linked, and its record."""
  t = st.root / "flow/form20/build_doc_"
  ex = st.export_dir("build_doc_")
  ex.mkdir(parents=True, exist_ok=True)
  g = ex / f"{key}.pdf.govdoc.json.zst"
  g.write_bytes(zstandard.ZstdCompressor().compress(text.encode()))
  (t / "output" / g.name).symlink_to(f"../../../../export/form20/build_doc_/{g.name}")
  r = {"name": f"{key}.pdf", "source": {"path": f"input/pdfs/mah/form20/{key.split('.')[1]}/{key}.pdf"}, "status": status,
       "output": {"sha256": hashlib.sha256(g.read_bytes()).hexdigest(), "size": 1}}
  if reason:
    r["problem"] = {"step": "scan_split", "reason": reason}
  (t / "output" / f"{key}.pdf.status.json").write_text(json.dumps(r, indent=2))
  return g


def test_clean():
  assert layout.clean(WHY) == "indic: deferred to a batch (batches/deferred.jsonl)"
  assert layout.clean('"file:///sessions/rcw-1/ec/cg-form20/import/pdfs/a.pdf"') == '"file:///cg-form20/import/pdfs/a.pdf"'
  assert layout.clean('"file:///Users/xy/orgpedia/mahform20/import/a.pdf"') == '"file:///mahform20/import/a.pdf"'
  for same in ("https://ceo.example/Users/a.pdf", "file:///mh-form20/import/a.pdf", "home/work"):
    assert layout.clean(same) == same


def test_layout(tmp_path, monkeypatch):
  st = load_state(repo(tmp_path))
  t = tmp_path / "flow/form20/build_doc_"
  g = task(st, K1, "done", text='{"url":"file:///Users/a/b/mah-form20/import/x.pdf"}')
  task(st, K2, "waiting", WHY)
  monkeypatch.chdir(tmp_path)
  (tmp_path / ".copier-answers.yml").write_text("_commit: abc\n_src_path: /Users/a/template.ec-form20\nstate: mah\n")
  assert layout.main([]) == 0
  assert zstandard.ZstdDecompressor().decompress(g.read_bytes(), 1000) == b'{"url":"file:///mah-form20/import/x.pdf"}'
  assert (tmp_path / ".copier-answers.yml").read_text().split("\n")[1] == "_src_path: gh:orgpedia/template.ec-form20"
  r = json.loads((t / f"output/{K1}.pdf.status.json").read_text())
  assert r["output"]["sha256"] == hashlib.sha256(g.read_bytes()).hexdigest()
  w = json.loads((t / f"output/{K2}.pdf.status.json").read_text())
  assert w["problem"]["reason"] == "indic: deferred to a batch (batches/deferred.jsonl)" and w["status"] == "waiting"
  assert f"/output/{K2}.pdf.govdoc.json.zst" in (t / ".gitignore").read_text() and K1 not in (t / ".gitignore").read_text()
  assert (t / f"input/pdfs/mah/form20/ge-2024/{K1}.pdf").read_bytes() == b"%PDF one"
  before = {p: p.stat().st_mtime_ns for p in tmp_path.rglob("*") if p.is_file() and p.name != "layout.seen"}
  layout.main([])
  assert before == {p: p.stat().st_mtime_ns for p in tmp_path.rglob("*") if p.is_file() and p.name != "layout.seen"}
  # the waiting Form read: its link is for git again
  p = t / f"output/{K2}.pdf.status.json"
  p.write_text(p.read_text().replace('"waiting"', '"done"'))
  layout.main(["--records"])
  assert not (t / ".gitignore").exists()


def test_template_files_leave_the_repositorys_own(tmp_path):
  root, made = tmp_path / "r", tmp_path / "m"
  for d, body in ((root, "mine\n"), (made, "template's\n")):
    (d / "import").mkdir(parents=True)
    for f in ("SPEC.md", "README.md", "makefile", "import/makefile"):
      (d / f).write_text(body)
  (root / "import/makefile").write_text("template's")  # only the last line's end differs
  assert layout.template_files(root, made) == ["makefile"]
  assert (root / "SPEC.md").read_text() == "mine\n" and (root / "makefile").read_text() == "template's\n"


def test_only_what_is_read_is_packed(tmp_path):
  st = load_state(repo(tmp_path))
  task(st, K1, "done")
  assert dataset.pack_pdfs(st) == (1, 1) and dataset.sources(st)[1] == 2
  assert (st.lfs / st.files_rel()).read_text().split() == [f"ge-2024/{K1}.pdf"]
  assert dataset.pack_pdfs(st, every=True) == (2, 2)
  assert dataset.sources(st)[1] == 0  # packed once: stays


def test_unread(tmp_path):
  st = load_state(repo(tmp_path))
  task(st, K1, "done")
  task(st, K2, "waiting", WHY)
  (tmp_path / "import/pdfs/mah/form20/ae-2024/mah.ae-2024.ac7.form20.pdf").write_bytes(b"%PDF three")  # K3's bytes
  rows, out = unread.unread(st)
  assert [(r["key"], r["kind"]) for r in rows] == [(K3, "scan"), (K2, "scan")]
  assert out == [("mah.ae-2024.ac7.form20", f"the same bytes as {K3}")]
