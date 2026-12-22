"""``ecform20 import`` (make import): LFS/ec-form20/ into import/ and export/ (the template's spec §E6, §E9).

* Each source import/pdfs.txt lists, from LFS/ (loose, or a member of its election's zip) into
  import/<kind>/<state>/<form>/<election>/<key>.<ext>, checked against the index's SHA-1; one already there with that SHA-1 is
  kept. **Unique by content:** a listed source whose bytes are another listed source's is left out of the list the
  flow reads (import/pdfs.txt is rewritten without it, the line kept as a comment) and named in
  import/src/duplicates.txt. A source the index does not name is listed in import/src/missing.txt.
* Each task's GovDoc files and paid answers out of LFS/'s zips into export/<form>/<task>/ (a file already there is kept).
"""

from __future__ import annotations

import sys
import zipfile
from pathlib import Path

from docflow.util.dataset import sha1_b32

from ecform20 import dataset
from ecform20.pull import index
from ecform20.state import State, listed, load_state


def source_bytes(st: State, key: str, member: str, zp: str) -> bytes | None:
  loose = st.lfs / st.member_rel(key, member)
  if loose.exists():
    return loose.read_bytes()
  z = st.lfs / zp
  if z.exists():
    try:
      with zipfile.ZipFile(z) as f:
        return f.read(member)
    except (KeyError, zipfile.BadZipFile):
      return None
  return None


def import_pdfs(st: State) -> dict[str, int]:
  from ecform20.pull import by_key
  from ecform20.state import KINDS
  keys = by_key(index(st))
  c = {"here": 0, "taken out": 0, "duplicates": 0, "missing": 0, "not in LFS": 0}
  seen: dict[str, str] = {}
  missing, dups, absent = [], [], []
  todo = []
  for _, _, key in listed(st.root):
    if key not in keys:
      from ecform20.state import election_of, form_of
      if any(any((st.imported / st.sources_rel(form_of(key), k) / election_of(key)).glob(f"{key}.*")) for k in KINDS):
        c["here, not on the dataset yet"] = c.get("here, not on the dataset yet", 0) + 1  # downloaded here
      else:
        missing.append(key)
      continue
    ms = keys[key]
    if ms[0].sha1 in seen and len(ms) == 1:
      dups.append(f"{key}\t{seen[ms[0].sha1]}")
      continue
    seen.setdefault(ms[0].sha1, key)
    todo += [(key, m) for m in ms]
  for key, m in todo:
    dest = st.imported / st.member_rel(key, m.member)
    if dest.exists() and dest.stat().st_size == m.size and sha1_b32(dest.read_bytes()) == m.sha1:
      c["here"] += 1
      continue
    data = source_bytes(st, key, m.member, m.zip)
    if data is None:
      absent.append(key)
      continue
    if sha1_b32(data) != m.sha1:
      raise SystemExit(f"import: {key} in LFS/ is not the index's (SHA-1): make pull_hf again")
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_name(dest.name + ".part")
    tmp.write_bytes(data)
    tmp.replace(dest)
    c["taken out"] += 1
  src = st.imported / "src"
  src.mkdir(parents=True, exist_ok=True)
  for name, rows in (("missing", missing), ("duplicates", dups), ("not_in_lfs", absent)):
    p = src / f"{name}.txt"
    if rows:
      p.write_text("".join(f"{r}\n" for r in rows))
    elif p.exists():
      p.write_text("")
  if dups:
    drop = {d.split("\t")[0] for d in dups}
    lst = st.imported / "pdfs.txt"
    out = []
    for line in lst.read_text(encoding="utf-8").splitlines():
      k = line.split("#", 1)[0].strip().rsplit("/", 1)[-1]
      out.append(f"# {line}   (the same bytes as another listed source: import/src/duplicates.txt)" if k in drop
                 else line)
    lst.write_text("".join(f"{x}\n" for x in out), encoding="utf-8")
  c["duplicates"], c["missing"], c["not in LFS"] = len(dups), len(missing), len(absent)
  return c


def write_data(st: State) -> int:
  """Each task's outside data from the package: the document profile state.yml names, into
  flow/<task>/src/data/profiles/<profile>.json (written again only when it differs); the files written."""
  if not st.profile:
    return 0
  src = Path(__file__).parent / "profiles" / f"{st.profile}.json"
  if not src.exists():
    raise SystemExit(f"import: no profile {st.profile} in ecform20/profiles/ (state.yml's profile)")
  n = 0
  for form, task in dataset.tasks(st):
    if form != "form20":  # the profile is the Form 20's
      continue
    dest = st.task(task, form) / "src" / "data" / "profiles" / src.name
    if not dest.exists() or dest.read_bytes() != src.read_bytes():
      dest.parent.mkdir(parents=True, exist_ok=True)
      dest.write_bytes(src.read_bytes())
      n += 1
  return n


def main(argv: list[str] | None = None) -> int:
  st = load_state()
  write_data(st)
  c = import_pdfs(st) if (st.imported / "pdfs.txt").exists() else {}
  if c:
    print("import: " + ", ".join(f"{v} {k}" for k, v in c.items() if v))
  for form, task in dataset.tasks(st):
    f, n = dataset.unpack(st, task, form)
    if f or n:
      print(f"import {form}/{task}: {f} GovDoc files, {n} paid answers into export/{form}/{task}/")
  if c.get("not in LFS"):
    print(f"import: {c['not in LFS']} listed sources not in LFS/ (import/src/not_in_lfs.txt): make pull_hf",
          file=sys.stderr)
    return 1
  return 0


if __name__ == "__main__":
  sys.exit(main())
