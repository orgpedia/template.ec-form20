"""The README's status table: what is read, and what waits for OCR."""

import json

from ecform20.imp import status


class Store:
  def keys(self):
    return ["ap.ge-2024.pc1.form20", "ap.ge-2024.pc2.form20", "ap.ge-2024.pc3.form20"]

  def status(self, kind, key):
    return "success" if kind == "downloadinfos" else ""


def test_read_and_waiting_come_from_the_flow(tmp_path):
  out = tmp_path / "flow/form20/build_doc_/output"
  out.mkdir(parents=True)
  for n, s in ((1, "done"), (2, "waiting")):
    (out / f"ap.ge-2024.pc{n}.form20.pdf.status.json").write_text(json.dumps({"status": s}))
  flow = status.in_the_flow(tmp_path)
  assert flow == {"ap.ge-2024.pc1.form20": "done", "ap.ge-2024.pc2.form20": "waiting"}
  assert "| ge-2024 |  | 3 | 3 | 1 | 1 | 0 | 0 | 0 |" in status.table(Store(), {}, flow)
