"""relayout: a repository in the layout before December 20 moved to <state>/form20/, nothing else changed."""

import hashlib
import json
import os

from govdoc.util.io import read_json, write_json

from ecform20 import relayout

from test_state import STATE_YML

K = "mah.ae-2019.ac42.form20"


def old_repo(root):
  (root / "state.yml").write_text(STATE_YML)
  pdf = root / f"import/pdfs/mah/ae-2019/{K}.pdf"
  pdf.parent.mkdir(parents=True)
  pdf.write_bytes(b"%PDF x")
  (root / "import/infos/mah/ae-2019").mkdir(parents=True)
  (root / "import/infos/mah/ae-2019/urlinfos.jsonl").write_text(json.dumps({"record_key": K}) + "\n")
  (root / "import/config/manifests").mkdir(parents=True)
  (root / "import/config/manifests/ae-2019.csv").write_text("district\n")
  (root / "import/config/settings.yml").write_text("layout: zips\n")
  (root / "import/pdfs.txt").write_text(f"# a list\nmah/ae-2019/{K}\n")
  t = root / "flow/build_doc_"
  (t / "src").mkdir(parents=True)
  (t / "src/flow.yml").write_text("flow: []\n")
  (t / "output").mkdir()
  link = t / f"input/pdfs/mah/ae-2019/{K}.pdf"
  link.parent.mkdir(parents=True)
  link.symlink_to(os.path.relpath(pdf, link.parent))
  ex = root / "export/build_doc_"
  (ex / "responses/ab").mkdir(parents=True)
  g = ex / f"{K}.pdf.govdoc.json.zst"
  write_json(g, {"source": {"url": f"file:///Users/x/mah-form20/import/pdfs/mah/ae-2019/{K}.pdf"}})
  (t / "output" / g.name).symlink_to(os.path.relpath(g, t / "output"))
  (t / "responses").symlink_to("../../export/build_doc_/responses")
  rec = {"name": f"{K}.pdf", "source": {"path": f"input/pdfs/mah/ae-2019/{K}.pdf"},
         "state": {"steps_seen": {"text": "a b 1"}}, "output": {"path": f"output/{g.name}", "sha256": "old"}}
  (t / "output" / f"{K}.pdf.status.json").write_text(json.dumps(rec))


def test_relayout(tmp_path, monkeypatch):
  old_repo(tmp_path)
  monkeypatch.chdir(tmp_path)
  assert relayout.main([]) == 0
  r = tmp_path
  assert (r / f"import/pdfs/mah/form20/ae-2019/{K}.pdf").read_bytes() == b"%PDF x"
  assert (r / "import/infos/mah/form20/ae-2019/urlinfos.jsonl").exists()
  assert (r / "import/config/form20/manifests/ae-2019.csv").exists() and (r / "import/config/settings.yml").exists()
  assert (r / "import/pdfs.txt").read_text() == f"# a list\nmah/form20/ae-2019/{K}\n"
  t, ex = r / "flow/form20/build_doc_", r / "export/form20/build_doc_"
  rec = json.loads((t / f"output/{K}.pdf.status.json").read_text())
  assert rec["source"]["path"] == f"input/pdfs/mah/form20/ae-2019/{K}.pdf"
  assert rec["state"]["steps_seen"] == {"text": "a b 1"}  # the stamps as they were
  g = ex / f"{K}.pdf.govdoc.json.zst"
  assert read_json(g)["source"]["url"].endswith(f"/import/pdfs/mah/form20/ae-2019/{K}.pdf")
  assert rec["output"]["sha256"] == hashlib.sha256(g.read_bytes()).hexdigest()
  assert (t / "output" / g.name).resolve() == g.resolve()
  assert (t / "responses").resolve() == (ex / "responses").resolve()
  assert not (t / "input/pdfs/mah/ae-2019").exists()
  assert not (r / "flow/build_doc_").exists() and not (r / "export/build_doc_").exists()
