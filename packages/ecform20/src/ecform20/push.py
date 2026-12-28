"""``ecform20 push`` (make push_hf, before the upload): import/<kind>/ and export/ into LFS/ec-form20/ (the template's
spec §E3, §E6): each domain's sources a zip an election, each task's GovDoc files a zip an election, its paid answers a zip a
month; the files lists and the indexes made from the zips. Refused for a trial, and while a task's output/ holds a
GovDoc file of its own (make export first). A source no flow has taken in yet stays in import/ (``--all``: packed too).
"""

from __future__ import annotations

import sys

from ecform20 import dataset
from ecform20.state import load_state


def unexported(st) -> list[str]:
  return sorted(str(p.relative_to(st.root)) for p in (st.root / "flow").glob(f"*/*/output/*{dataset.GOVDOC}")
                if p.is_file() and not p.is_symlink())


def main(argv: list[str] | None = None) -> int:
  every = "--all" in (sys.argv[1:] if argv is None else argv)
  st = load_state()
  if st.kind == "trial":
    sys.exit("push: a trial never pushes")
  left = unexported(st)
  if left:
    sys.exit(f"push: {len(left)} GovDoc files not exported ({left[0]}…): make export first")
  for kind, form in dataset.forms(st):
    w, n = dataset.pack_pdfs(st, form, kind, every)
    held = dataset.sources(st, form, kind, every)[1]
    print(f"push {kind}/{form}: {n} sources into {w} zips (LFS/{st.dataset.split('/')[-1]}/{st.sources_rel(form, kind)}/)"
          + (f"; {held} not read by the flow yet, left in import/" if held else ""))
  for form, task in dataset.tasks(st):
    gw, gn = dataset.pack_govdocs(st, task, form)
    rw, rn = dataset.pack_responses(st, task, form)
    print(f"push {form}/{task}: {gn} GovDoc files into {gw} election zips; {rn} paid answers into {rw} month zips")
  return 0


if __name__ == "__main__":
  sys.exit(main())
