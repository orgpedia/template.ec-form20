"""Between a state's repository and the dataset's local copy, LFS/ec-form20/ (the template's spec §E3, §E6).

  LFS/ec-form20/<kind>/<state>/<form>/<election>.zip             a domain's sources (<key>.<ext>), stored; the kind
                                                                 its files' (pdfs for form20, xlsx for pslists)
  LFS/ec-form20/<kind>/<state>/<form>/<state>_<form>_files.txt   <election>/<member>, every member
  LFS/ec-form20/<kind>/<state>/<form>/<state>_<form>_index.tsv   zip, member, first and last byte, size, SHA-1
  LFS/ec-form20/govdocs/<state>/<form>/<task>/<election>.zip     a task's GovDoc files (<key>.pdf.govdoc.json.zst), stored
  LFS/ec-form20/govdocs/<state>/<form>/<task>/<state>_<task>_files.txt, <state>_<task>_index.tsv
  LFS/ec-form20/responses/<state>/<form>/<task>/<YYYY-MM>.zip    a task's paid answers, by the month paid for, each
                                                                 member deflated (<k[:2]>/<k>.json)
  LFS/ec-form20/responses/<state>/<form>/<task>/<state>_<task>_responses.txt

The form is the domain below the state (form20, pslists); a task is flow/<form>/<task>/, its files export/<form>/<task>/.

Zips are made the same way every time (names sorted, stored or each member deflated alone, times fixed), so an
election that did not change packs to the same bytes and is not uploaded again. A paid answer is packed once, into the
month of its file's time, and that month's zip only gains members after.

  pack(...)    import/<kind>/ and export/ into LFS/ (ecform20 push; make push_hf uploads LFS/'s folders)
  unpack(...)  LFS/ into export/ (ecform20 import)
"""

from __future__ import annotations

import os
import time
import zipfile
import zlib
from collections import defaultdict
from datetime import datetime
from pathlib import Path

from docflow.util.dataset import write_index

from ecform20.state import State, election_of

FIXED = (1980, 1, 1, 0, 0, 0)
GOVDOC = ".govdoc.json.zst"


def write_zip(path: Path, members: dict[str, bytes], deflate: bool = False) -> bool:
  """The zip of these members, made the same way every time; False when the file already had these bytes."""
  path.parent.mkdir(parents=True, exist_ok=True)
  tmp = path.with_name(path.name + ".part")
  kind = zipfile.ZIP_DEFLATED if deflate else zipfile.ZIP_STORED
  with zipfile.ZipFile(tmp, "w", kind) as z:
    for name in sorted(members):
      zi = zipfile.ZipInfo(name, FIXED)
      zi.compress_type, zi.external_attr, zi.create_system = kind, 0o644 << 16, 3
      z.writestr(zi, members[name], compress_type=kind, compresslevel=9 if deflate else None)
  if path.exists() and path.read_bytes() == tmp.read_bytes():
    tmp.unlink()
    return False
  tmp.replace(path)
  return True


def read_zip(path: Path) -> dict[str, bytes]:
  if not path.exists():
    return {}
  with zipfile.ZipFile(path) as z:
    return {n: z.read(n) for n in z.namelist()}


def crcs(path: Path) -> dict[str, int]:
  if not path.exists():
    return {}
  with zipfile.ZipFile(path) as z:
    return {i.filename: i.CRC for i in z.infolist()}


def key_of(member: str) -> str:
  """A source's key from a member's name: <key>.pdf, <key>.pdf.govdoc.json.zst, <key>.govdoc.json.zst,
  <key>.en.xlsx: the name up to its form (…form20, …pslist)."""
  import re
  n = member.rsplit("/", 1)[-1]
  m = re.match(r"^(.+?\.(?:form20|pslist))(?:\.|$)", n)
  if m:
    return m.group(1)
  if n.endswith(GOVDOC):
    n = n[:-len(GOVDOC)]
  return n.rsplit(".", 1)[0] if "." in n else n


def files_list(folder: Path, out: Path) -> int:
  lines = []
  for zp in sorted(folder.glob("*.zip")):
    with zipfile.ZipFile(zp) as z:
      lines += [f"{zp.stem}/{n}" for n in sorted(z.namelist())]
  text = "".join(f"{x}\n" for x in lines)
  if not out.exists() or out.read_text() != text:
    out.write_text(text)
  return len(lines)


def pack_by_election(files: dict[str, Path], folder: Path, keep: set[str] | None = None) -> tuple[int, int]:
  """(zips written, members packed): each file into its election's zip, the zip made again only when a member is new
  or changed; with `keep`, a member whose key is not in it leaves its zip (a source taken off). {member: path}."""
  by: dict[str, dict[str, Path]] = defaultdict(dict)
  for member, p in files.items():
    by[election_of(key_of(member))][member] = p
  written = packed = 0
  if keep is not None:
    for zp in sorted(folder.glob("*.zip")):
      members = read_zip(zp)
      kept = {n: b for n, b in members.items() if key_of(n) in keep}
      if len(kept) < len(members):
        if kept:
          written += write_zip(zp, kept)
        else:
          zp.unlink()
          written += 1
  for election, members in sorted(by.items()):
    zp = folder / f"{election}.zip"
    have = crcs(zp)
    changed = {n: p for n, p in members.items() if have.get(n) != zlib.crc32(p.read_bytes())}
    if not changed:
      continue
    data = read_zip(zp)
    data.update({n: p.read_bytes() for n, p in changed.items()})
    written += write_zip(zp, data)
    packed += len(changed)
  return written, packed


def forms(st: State) -> list[tuple[str, str]]:
  """(kind, form): the sources this repository has (import/<kind>/<state>/<form>/), pdfs/mah/form20 first."""
  from ecform20.state import FORMS, KINDS
  return [(k, f) for f in FORMS for k in KINDS if (st.imported / st.sources_rel(f, k)).is_dir()]


def recorded(st: State) -> set[str]:
  """The keys of the sources a flow of this repository has taken in: those with a status record."""
  return {key_of(p.name[:-len(".status.json")]) for p in (st.root / "flow").glob("*/*/output/*.status.json")}


def sources(st: State, form: str = "form20", kind: str = "pdfs", every: bool = False) -> tuple[dict[str, Path], int]:
  """({member: path}, how many are held back): what of import/<kind>/<state>/<form>/ goes to the dataset. Only what a
  flow has taken in, and what is in the zips already (spec.md §E8); a repository with no status record yet, or
  `every`: all of it."""
  src = st.imported / st.sources_rel(form, kind)
  files = {p.name: p for p in sorted(src.glob("*/*")) if p.is_file() and not p.name.endswith(".part")
           and p.name != ".DS_Store"} if src.exists() else {}
  known = set() if every else recorded(st)
  if not known:
    return files, 0
  packed = {n for zp in (st.lfs / st.sources_rel(form, kind)).glob("*.zip") for n in crcs(zp)}
  kept = {n: p for n, p in files.items() if n in packed or key_of(n) in known}
  return kept, len(files) - len(kept)


def pack_pdfs(st: State, form: str = "form20", kind: str = "pdfs", every: bool = False) -> tuple[int, int]:
  """import/<kind>/<state>/<form>/<election>/<key>.<ext> into LFS/'s zips (`sources` says which), then the files list
  and the index."""
  files, _ = sources(st, form, kind, every)
  out = st.lfs / st.sources_rel(form, kind)
  if not files and not out.exists():
    return 0, 0
  out.mkdir(parents=True, exist_ok=True)
  w, n = pack_by_election(files, out)
  files_list(out, st.lfs / st.files_rel(form, kind))
  write_index(out, st.sources_rel(form, kind), st.lfs / st.index_rel(form, kind))
  return w, n


def pack_govdocs(st: State, task: str, form: str = "form20") -> tuple[int, int]:
  """export/<form>/<task>/'s GovDoc files into LFS/'s zips, a zip an election; a source with no status record in the
  task's output/ (pruned) leaves its zip; a Form still waiting for OCR, its scanned pages not read yet, stays out."""
  src = st.export_dir(task, form)
  files = {p.name: p for p in sorted(src.glob(f"*{GOVDOC}"))} if src.exists() else {}
  out = st.lfs / st.govdocs_rel(task, form)
  known = {key_of(p.name[:-len(".status.json")]) for p in (st.task(task, form) / "output").glob("*.status.json")
           if '"status": "waiting"' not in p.read_text(encoding="utf-8")}
  files = {n: p for n, p in files.items() if key_of(n) in known} if known else files
  if not files and not out.exists():
    return 0, 0
  out.mkdir(parents=True, exist_ok=True)
  w, n = pack_by_election(files, out, keep=known or None)
  files_list(out, out / f"{st.code}_{task}_files.txt")
  write_index(out, st.govdocs_rel(task, form), out / f"{st.code}_{task}_index.tsv")
  return w, n


def pack_responses(st: State, task: str, form: str = "form20", src: Path | None = None) -> tuple[int, int]:
  """(months written, answers packed): the paid answers not packed yet, each into the month of its file's time."""
  src = src or st.export_dir(task, form) / "responses"
  out = st.lfs / st.responses_rel(task, form)
  listing = out / f"{st.code}_{task}_responses.txt"
  done = {x.split("/", 1)[1] for x in listing.read_text().split()} if listing.exists() else set()
  new: dict[str, dict[str, Path]] = defaultdict(dict)
  for p in sorted(src.glob("*/*.json")) if src.exists() else []:
    member = f"{p.parent.name}/{p.name}"
    if member not in done:
      new[datetime.fromtimestamp(p.stat().st_mtime).strftime("%Y-%m")][member] = p
  written = packed = 0
  for m, files in sorted(new.items()):
    zp = out / f"{m}.zip"
    members = read_zip(zp)
    members.update({n: f.read_bytes() for n, f in files.items()})
    written += write_zip(zp, members, deflate=True)
    packed += len(files)
  if out.exists():
    files_list(out, listing)
  return written, packed


def unpack(st: State, task: str, form: str = "form20") -> tuple[int, int]:
  """(files, answers) taken out of LFS/'s zips into export/<form>/<task>/: a file already there is kept (it is newer);
  an answer gets its month's first day as its time, so it is never packed into another month."""
  dest = st.export_dir(task, form)
  files = answers = 0
  for zp in sorted((st.lfs / st.govdocs_rel(task, form)).glob("*.zip")):
    with zipfile.ZipFile(zp) as z:
      for n in z.namelist():
        p = dest / n
        if not p.exists() and not p.is_symlink():
          p.parent.mkdir(parents=True, exist_ok=True)
          p.write_bytes(z.read(n))
          files += 1
  for zp in sorted((st.lfs / st.responses_rel(task, form)).glob("*.zip")):
    at = time.mktime(time.strptime(zp.stem + "-01", "%Y-%m-%d"))
    with zipfile.ZipFile(zp) as z:
      for n in z.namelist():
        p = dest / "responses" / n
        if not p.exists():
          p.parent.mkdir(parents=True, exist_ok=True)
          p.write_bytes(z.read(n))
          os.utime(p, (at, at))
          answers += 1
  return files, answers


def tasks(st: State) -> list[tuple[str, str]]:
  """(form, task): the state's tasks laid out by task (a flow/<form>/<task>/src/flow.yml), in name order."""
  return sorted((p.parents[2].name, p.parents[1].name) for p in (st.root / "flow").glob("*/*/src/flow.yml"))
