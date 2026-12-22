"""IndicOCR's batch answers read straight from the Modal Volume, not through the OCR workspace API's web endpoint
(the person's request of December 13: images go up and answers come down through the Volume).

docflow's batch code (docflow/batch.py) already puts the images into the `ocr-workspaces` Volume in blocks of 500 with
one commit each; it reads a finished batch's `output.jsonl` and `errors.jsonl` through the API, a stream of hundreds
of MB for a large batch. The doc repository is not to change for this (the person, December 13), so ecform20 swaps
docflow's reader, `batch._lines`, for one that copies the file from the Volume
(`/<workspace>/batches/<batch id>/<output|errors>.jsonl`, the API's layout: paddleocr-modal/ocr_workspace.py) and
reads it line by line. If the Volume read fails the API's is used, as before. Loaded with ecform20's tasks, so any
`docflow run --batches` in this repository uses it; `ECFORM20_VOLUME_READ=0` turns it off (`MAHFORM20_VOLUME_READ=0`, the old name, too).

It changes no answer, no key and no stamp: the same file, fetched another way.
"""

from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path
from typing import Any, Iterator

NAMES = {"output": "output.jsonl", "errors": "errors.jsonl"}


def fetch(ws: Any, batch_id: str, which: str, to: Path) -> int:
  """A batch's output or errors file copied from the Volume into `to`; its size."""
  from docflow import batch
  n = 0
  with open(to, "wb") as out:
    for chunk in batch._volume().read_file(f"/{ws.name}/batches/{batch_id}/{NAMES[which]}"):
      out.write(chunk)
      n += len(chunk)
  return n


def install() -> None:
  """Swap docflow's reader for the Volume's, keeping the API's as the fallback."""
  if "0" in (os.environ.get("ECFORM20_VOLUME_READ"), os.environ.get("MAHFORM20_VOLUME_READ")):
    return
  try:
    from docflow import batch
  except ImportError:  # docflow without its batch code: nothing to swap
    return
  if getattr(batch._lines, "_ecform20", False):
    return
  api_lines = batch._lines

  def lines(ws: Any, batch_id: str, which: str) -> Iterator[dict[str, Any]]:
    with tempfile.TemporaryDirectory() as tmp:
      f = Path(tmp) / NAMES[which]
      try:
        size = fetch(ws, batch_id, which, f)
      except Exception as e:  # not on the Volume, or no Modal login: the API's way
        ws.out.write(f"  {which} of {batch_id}: not read from the Volume ({type(e).__name__}: {e}); "
                     f"through the API\n")
        yield from api_lines(ws, batch_id, which)
        return
      ws.out.write(f"  {which} of {batch_id}: {size / 1e6:.1f} MB from the Volume\n")
      with open(f, encoding="utf-8") as lines_:
        for line in lines_:
          if line.strip():
            yield json.loads(line)

  lines._ecform20 = True  # type: ignore[attr-defined]
  batch._lines = lines
