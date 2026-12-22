"""``ecform20 pull`` (make pull_hf): what import/pdfs.txt lists, from the dataset into LFS/ec-form20/ (the template's
spec §E6), every file read at one commit of the dataset (kept in LFS/ec-form20/revision.txt).

1. Each domain's index (<kind>/<state>/<form>/<state>_<form>_index.tsv: pdfs/ for form20, xlsx/ for pslists) and
   files list.
2. Each listed source not here with the index's SHA-1 (loose in LFS/, or a member of its election's zip): from
   ``--from <folder>`` (PDFS_FROM) when the folder has it with that SHA-1 (at the dataset's path, at import/'s, or by
   name), linked or with ``--copy`` copied; else from the dataset, by range requests on its election's zip when the
   election's wanted bytes are under half the zip's, else the whole zip.
3. Each task's GovDoc zips of the listed elections whose export/<task>/ lacks a file of; every paid answer of the
   state (``--no-govdocs`` leaves both).

A source the index does not name is not on the dataset: ``ecform20 import`` lists it in import/src/missing.txt.
"""

from __future__ import annotations

import argparse
import os
import sys
import zipfile
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from docflow.util.dataset import Member, fetch_range, read_index, sha1_b32

from ecform20.dataset import tasks
from ecform20.state import State, listed, load_state


def revision(repo: str) -> str:
  from huggingface_hub import HfApi
  return HfApi().dataset_info(repo).sha


def get_file(st: State, path: str, rev: str) -> Path | None:
  """A file of the dataset at a commit, into LFS/ at its path; None when the dataset has no such file."""
  from huggingface_hub import hf_hub_download
  from huggingface_hub.errors import EntryNotFoundError
  try:
    return Path(hf_hub_download(st.dataset, path, repo_type="dataset", revision=rev, local_dir=st.lfs))
  except EntryNotFoundError:
    return None


def index(st: State) -> dict[str, Member]:
  """{key: member} of the state's indexes in LFS/, every domain's."""
  from ecform20.dataset import key_of
  from ecform20.state import FORMS, KINDS
  out: dict[str, Member] = {}
  for form in FORMS:
    for kind in KINDS:
      p = st.lfs / st.index_rel(form, kind)
      if p.exists():
        out.update({f"{key_of(m.member)}\t{m.member}": m for m in read_index(p)})
  return out


def by_key(idx: dict[str, Member]) -> dict[str, list[Member]]:
  """{key: [member, …]}: a key may have several files (a list's .csv and .pdf; .en.xlsx and .mr.xlsx)."""
  from ecform20.dataset import key_of
  out: dict[str, list[Member]] = {}
  for m in idx.values():
    out.setdefault(key_of(m.member), []).append(m)
  return out


def here(st: State, key: str, m: Member) -> bool:
  """Whether the source is in LFS/ with the index's bytes; a loose copy that is not is removed."""
  loose = st.lfs / st.member_rel(key, m.member)
  if loose.exists() or loose.is_symlink():
    if loose.exists() and sha1_b32(loose.read_bytes()) == m.sha1:
      return True
    loose.unlink()
    return False
  zp = st.lfs / m.zip
  if zp.exists():
    try:
      with zipfile.ZipFile(zp) as z:
        return sha1_b32(z.read(m.member)) == m.sha1
    except (KeyError, zipfile.BadZipFile):
      return False
  return False


def find_in(folder: Path, st: State, key: str, m: Member, names: dict[str, Path]) -> Path | None:
  for p in (folder / st.member_rel(key, m.member), folder / st.member_rel(key, m.member).split("/", 1)[1],
            folder / m.member):
    if p.is_file():
      return p
  if not names:
    names.update({p.name: p for p in sorted(folder.rglob("*.pdf"))})
  return names.get(m.member)


def write_loose(dest: Path, data: bytes) -> None:
  dest.parent.mkdir(parents=True, exist_ok=True)
  tmp = dest.with_name(dest.name + ".part")
  tmp.write_bytes(data)
  tmp.replace(dest)


def pull_pdfs(st: State, rev: str, folder: Path | None = None, copy: bool = False, fetch: bool = True,
              get=get_file, ranged=fetch_range) -> Counter:
  idx = index(st)
  keys = by_key(idx)
  zip_bytes: dict[str, int] = defaultdict(int)
  for m in idx.values():
    zip_bytes[m.zip] += m.size
  c: Counter = Counter()
  names: dict[str, Path] = {}
  wanted: dict[str, list[tuple[str, Member]]] = defaultdict(list)
  todo = []
  for _, _, key in listed(st.root):
    if key not in keys:
      c["not on the dataset"] += 1
    todo += [(key, m) for m in keys.get(key, [])]
  for key, m in todo:
    if here(st, key, m):
      c["here"] += 1
      continue
    if folder is not None:
      p = find_in(folder, st, key, m, names)
      if p is not None and p.stat().st_size == m.size and sha1_b32(p.read_bytes()) == m.sha1:
        dest = st.lfs / st.member_rel(key, m.member)
        if copy:
          write_loose(dest, p.read_bytes())
          c["copied from the folder"] += 1
        else:
          dest.parent.mkdir(parents=True, exist_ok=True)
          dest.symlink_to(p.resolve())
          c["linked from the folder"] += 1
        continue
      c["not in the folder" if p is None else "the folder's copy differs"] += 1
      if not fetch:
        c.setdefault("_missed", []).append(key)
        continue
    wanted[m.zip].append((key, m))
  ranges, wholes = [], []
  for zp, items in sorted(wanted.items()):
    if sum(m.size for _, m in items) * 2 < zip_bytes[zp]:
      ranges += items
    else:
      wholes.append((zp, len(items)))
  if ranges:
    token = os.environ.get("HF_TOKEN")
    with ThreadPoolExecutor(8) as ex:
      list(ex.map(lambda km: write_loose(st.lfs / st.member_rel(km[0], km[1].member), ranged(st.dataset, rev, km[1], token)), ranges))
    c["fetched by range"] += len(ranges)
  for zp, n in wholes:
    get(st, zp, rev)
    c["fetched in whole zips"] += n
    c["zips"] += 1
  return c


def pull_govdocs(st: State, rev: str, get=get_file) -> Counter:
  """Each task's GovDoc zips of the listed elections that export/<form>/<task>/ lacks a file of; every paid answer."""
  c: Counter = Counter()
  elections = {e for _, e, _ in listed(st.root)}
  for form, task in tasks(st):
    g, r = st.govdocs_rel(task, form), st.responses_rel(task, form)
    files = get(st, f"{g}/{st.code}_{task}_files.txt", rev)
    if files is not None:
      lack = set()
      for line in files.read_text().split():
        e, n = line.split("/", 1)
        if e in elections and not (st.export_dir(task, form) / n).exists():
          lack.add(e)
      for e in sorted(lack):
        get(st, f"{g}/{e}.zip", rev)
        c[f"{form}/{task}: GovDoc zips"] += 1
    answers = get(st, f"{r}/{st.code}_{task}_responses.txt", rev)
    if answers is not None:
      for m in sorted({x.split("/", 1)[0] for x in answers.read_text().split()}):
        get(st, f"{r}/{m}.zip", rev)
        c[f"{form}/{task}: answer zips"] += 1
  return c


def main(argv: list[str] | None = None) -> int:
  a = argparse.ArgumentParser(prog="ecform20 pull", description=__doc__.splitlines()[0])
  a.add_argument("--from", dest="folder", type=Path, help="a folder with the PDFs on this disk (PDFS_FROM)")
  a.add_argument("--copy", action="store_true", help="copy the folder's PDFs instead of linking them")
  a.add_argument("--fetch", action="store_true", help="with --from: fetch what the folder lacks (else it fails)")
  a.add_argument("--index-only", action="store_true", help="only the index, the files list and the infos")
  a.add_argument("--no-govdocs", action="store_true", help="no GovDoc file nor paid answer")
  o = a.parse_args(argv)
  st = load_state()
  rev = revision(st.dataset)
  st.lfs.mkdir(parents=True, exist_ok=True)
  (st.lfs / "revision.txt").write_text(rev + "\n")
  from ecform20.state import FORMS, KINDS
  for form in FORMS:
    for kind in KINDS:
      for f in (st.index_rel(form, kind), st.files_rel(form, kind)):
        get_file(st, f, rev)  # a kind the state has no sources of is not on the dataset: passed over
  if o.index_only:
    print(f"pull: {st.code}'s index at {rev[:10]}")
    return 0
  if not (st.imported / "pdfs.txt").exists():
    sys.exit("pull: no import/pdfs.txt (make list_all)")
  folder = o.folder.expanduser().resolve() if o.folder else None
  c = pull_pdfs(st, rev, folder, o.copy, fetch=o.fetch or folder is None)
  missed = c.pop("_missed", [])
  if not o.no_govdocs:
    c.update(pull_govdocs(st, rev))
  print("pull_hf: " + ", ".join(f"{v} {k}" for k, v in sorted(c.items())) + f"; the dataset at {rev[:10]}")
  if missed:
    out = st.imported / "src" / "not_in_folder.txt"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("".join(f"{k}\n" for k in missed))
    print(f"pull_hf: {len(missed)} PDFs not in {folder} and not fetched ({out}): PDFS_FETCH=1 fetches them",
          file=sys.stderr)
    return 1
  return 0


if __name__ == "__main__":
  sys.exit(main())
