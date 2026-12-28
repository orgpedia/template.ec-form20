"""``ecform20 layout``: a state's repository made ready for check-in (the template's spec §E8). Run from inside it; what
is done is passed over, so it can be run again.

  ecform20 layout --rendered <folder>   the template's files put in, from the template rendered for this state (copier's
                                        output; scripts/checkin.sh makes it); then everything below
  ecform20 layout                       this machine's folder names taken out of the GovDoc files and the status
                                        records; each read Form's link to its source in input/; the records, as below
  ecform20 layout --records             only the records: no machine's path in one, and the links of the Forms still
                                        waiting (their GovDoc files are not on the dataset) kept out of git by the
                                        task's .gitignore. The last step of make export.
"""

from __future__ import annotations

import argparse
import base64
import hashlib
import io
import json
import os
import re
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

from ecform20.dataset import GOVDOC
from ecform20.state import State, load_state

# the repository's own once made (copier.yml's _skip_if_exists, and the READMEs the programs write tables into)
OWN = {"SPEC.md", "README.md", "import/README.md", "import/config/settings.yml", "import/config/form20/record_keys.yml",
       "import/config/form20/manifests/README.md", "flow/form20/build_doc_/conf/README.md",
       "flow/form20/build_doc_/README.md", ".copier-answers.yml"}
HOME = r"/(?:Users|home|sessions|private|root)/"
# file:///Users/<anyone>/…/<code>-form20/ → file:///<code>-form20/ ; mahform20 is Maharashtra's first repository
URL = re.compile(rf"file://{HOME}[^\"\s]*?/(\w+-form20|mahform20(?:_old)?)/")
# a waiting record's reason: indic: deferred to a batch (/Users/…/build_doc_/batches/deferred.jsonl)
TASK_PATH = re.compile(rf"{HOME}[^\"\s()]*?/flow/\w+/\w+/")
IGNORED = "# Forms still waiting for OCR: their GovDoc files are not on the dataset yet (written by ecform20 layout)\n"


def clean(text: str) -> str:
  """The text without a machine's folders: a file URL from the repository's name, a task's file from the task."""
  return TASK_PATH.sub("", URL.sub(r"file:///\1/", text))


def put(path: Path, data: bytes) -> None:
  """The bytes in place of the file's, at once, its time kept."""
  tmp = path.with_name(path.name + ".new")
  tmp.write_bytes(data)
  if path.exists():
    st = path.stat()
    os.utime(tmp, ns=(st.st_atime_ns, st.st_mtime_ns))
  os.replace(tmp, path)


def template_files(root: Path, rendered: Path) -> list[str]:
  """The template's files put in where they differ (more than by a last line's end); the repository's own are left."""
  out = []
  for p in sorted(rendered.rglob("*")):
    rel = str(p.relative_to(rendered))
    if not p.is_file() or p.is_symlink():
      continue
    q = root / rel
    if q.exists() and (rel in OWN or q.read_bytes().rstrip() == p.read_bytes().rstrip()):
      continue
    q.parent.mkdir(parents=True, exist_ok=True)
    q.write_bytes(p.read_bytes())
    out.append(rel)
  return out


def clean_govdoc(job: tuple[str, str]) -> int:
  """One GovDoc file without a machine's folders, and its new hashes in its status record; 0: nothing to do."""
  import zstandard
  path, record = Path(job[0]), Path(job[1])
  raw = path.read_bytes()
  text = zstandard.ZstdDecompressor().stream_reader(io.BytesIO(raw)).read().decode("utf-8")
  new = clean(text)
  if new == text:
    return 0
  z = zstandard.ZstdCompressor(level=10).compress(new.encode("utf-8"))
  put(path, z)
  if record.exists():
    body = record.read_text(encoding="utf-8")
    r = json.loads(body)
    if (r.get("output") or {}).get("sha256") == hashlib.sha256(raw).hexdigest():
      r["output"].update(sha256=hashlib.sha256(z).hexdigest(),
                         sha1=base64.b32encode(hashlib.sha1(z).digest()).decode(), size=len(z))
      put(record, (json.dumps(r, indent=1 if '\n "' in body[:20] else 2, ensure_ascii=False) + "\n").encode("utf-8"))
  return 1


def tasks(st: State) -> list[tuple[Path, Path]]:
  """(flow/<form>/<task>, export/<form>/<task>) of each task that has an output/."""
  return [(p.parent, st.export_dir(p.parent.name, p.parents[1].name))
          for p in sorted((st.root / "flow").glob("*/*/output")) if p.is_dir()]


def govdocs(task: Path, exported: Path) -> tuple[int, int]:
  """(files, files rewritten); the ones looked at before, by time and size, are passed over (logs/layout.seen)."""
  out = task / "output"
  docs = [p for p in out.glob(f"*{GOVDOC}") if not p.is_symlink()] + list(exported.glob(f"*{GOVDOC}"))
  seen = task / "logs" / "layout.seen"
  seen.parent.mkdir(exist_ok=True)
  was = set(seen.read_text().split("\n")) if seen.exists() else set()
  first = f"rules {hashlib.sha1((URL.pattern + TASK_PATH.pattern).encode()).hexdigest()}"  # other rules: all again
  if first not in was:
    was = set()

  def tag(p: Path) -> str:
    return f"{p.name} {p.stat().st_mtime_ns} {p.stat().st_size}"
  jobs = [(str(p), str(out / (p.name[:-len(GOVDOC)] + ".status.json"))) for p in docs if tag(p) not in was]
  n = 0
  if len(jobs) > 50:
    with ProcessPoolExecutor() as ex:
      n = sum(ex.map(clean_govdoc, jobs, chunksize=8))
  else:
    n = sum(map(clean_govdoc, jobs))
  seen.write_text("\n".join([first, *map(tag, docs)]))
  return len(docs), n


def source_links(st: State, task: Path) -> int:
  """Each record's source linked in input/ where the link is missing or leads nowhere."""
  n = 0
  for p in (task / "output").glob("*.status.json"):
    m = re.search(r'"path": "(input/[^"]+)"', p.read_text(encoding="utf-8"))
    if not m:
      continue
    link, src = task / m[1], st.imported / m[1].removeprefix("input/")
    if not link.exists() and src.exists():
      link.parent.mkdir(parents=True, exist_ok=True)
      if link.is_symlink():
        link.unlink()
      link.symlink_to(os.path.relpath(src, link.parent))
      n += 1
  return n


def records(task: Path) -> tuple[int, int]:
  """(records rewritten without a machine's path, Forms waiting): the waiting ones' links listed in .gitignore."""
  n, waiting = 0, []
  for p in sorted((task / "output").glob("*.status.json")):
    body = p.read_text(encoding="utf-8")
    new = clean(body)
    if new != body:
      put(p, new.encode("utf-8"))
      n += 1
    if '"status": "waiting"' in body and json.loads(body).get("status") == "waiting":
      waiting.append(p.name[:-len(".status.json")] + GOVDOC)
  ignore = task / ".gitignore"
  text = IGNORED + "".join(f"/output/{x}\n" for x in waiting)
  if waiting and (not ignore.exists() or ignore.read_text(encoding="utf-8") != text):
    ignore.write_text(text, encoding="utf-8")
  elif not waiting and ignore.exists() and ignore.read_text(encoding="utf-8").startswith(IGNORED):
    ignore.unlink()
  return n, len(waiting)


def answers(root: Path) -> None:
  """.copier-answers.yml names the template on GitHub, not a folder of this machine (copier update reads it)."""
  p = root / ".copier-answers.yml"
  if p.exists():
    old = p.read_text(encoding="utf-8")
    new = re.sub(r"^_src_path: [/~.].*$", "_src_path: gh:orgpedia/template.ec-form20", old, flags=re.M)
    if new != old:
      p.write_text(new, encoding="utf-8")


def main(argv: list[str] | None = None) -> int:
  ap = argparse.ArgumentParser(prog="ecform20 layout")
  ap.add_argument("--rendered", type=Path)
  ap.add_argument("--records", action="store_true")
  a = ap.parse_args(argv)
  st = load_state()
  if a.rendered:
    if load_state(a.rendered).code != st.code:
      raise SystemExit(f"layout: {a.rendered} is not rendered for {st.code}")
    put_in = template_files(st.root, a.rendered)
    print(f"layout: {len(put_in)} of the template's files put in" + (f": {', '.join(put_in)}" if put_in else ""))
  answers(st.root)
  for task, exported in tasks(st):
    if not a.records:
      n, k = govdocs(task, exported)
      print(f"layout: {n} GovDoc files, {k} rewritten; {source_links(st, task)} links to sources added")
    k, w = records(task)
    print(f"layout: {k} records rewritten; {w} Forms waiting for OCR, their links kept out of git")
  return 0
