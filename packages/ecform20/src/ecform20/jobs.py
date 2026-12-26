"""build_doc_ in several processes (`make flow JOBS=4`): the Forms listed in import/pdfs.txt split into lists of
about equal pages, one `docflow run --files <list>` a list, side by side, each a program of its own; then the
makefile's one ordinary `docflow run` over all of them, which passes over the Forms done and writes the run's
summary and its lists of failed and held Forms. No change to docflow: each run reads and writes only its own Forms'
files (their GovDoc files and status records), and a saved answer is written whole under a new name, then renamed.

    python -m ecform20.jobs --jobs 4 [--stop-by 23:30]          from flow/form20/build_doc_, after `make input`

Each run's messages go to logs/info.<n>.log; its progress lines to the terminal, each marked [job n]. Ctrl+C stops
them all; the next `make flow JOBS=4` goes on from where they were.
"""

from __future__ import annotations

import argparse
import json
import os
import shlex
import signal
import subprocess
import sys
import threading
from pathlib import Path

DOCFLOW = os.environ.get("DOCFLOW", "uv run --no-sync docflow")  # the command, as the makefile runs it


def page_counts() -> dict[str, int]:
  """Each Form's pages, by its record key, from the import's measurements (import/infos/<state>/form20/<election>/pdfinfos.jsonl)."""
  from ecform20.state import find_root
  out = {}
  if (listed_pages := os.environ.get("FORM20_PAGES")) and Path(listed_pages).exists():  # text_run's todo.tsv
    for line in Path(listed_pages).read_text(encoding="utf-8").splitlines():
      cells = line.split("\t")
      out[cells[2]] = int(cells[3])
  for path in sorted((find_root() / "import" / "infos").glob("*/form20/*/pdfinfos.jsonl")):
    for line in path.read_text(encoding="utf-8").splitlines():
      if line.strip():
        row = json.loads(line)
        out[row["record_key"]] = int(row.get("page_count") or 1)
  return out


def listed(task: Path) -> set[str]:
  """The record keys import/pdfs.txt lists (`<state>/<form>/<election>/<record key>` a line)."""
  from ecform20.state import find_root, listed as listed_
  return {k for _, _, k in listed_(find_root(task))}


def split(task: Path, jobs: int) -> list[tuple[int, list[str]]]:
  """The listed Forms that `make input` registered (their status records in output/) dealt into `jobs` lists, the
  largest first, each to the list with the fewest pages so far: [(pages, [file id, ...]), ...]."""
  pages, keys = page_counts(), listed(task)
  forms = []
  for p in sorted((task / "output").glob("*.status.json")):
    rec = json.loads(p.read_text(encoding="utf-8"))
    key = (rec.get("name") or "").removesuffix(".pdf")
    if rec.get("file_id") and key in keys:
      forms.append((rec.get("pages") or pages.get(key, 1), key, rec["file_id"]))
  parts: list[tuple[int, list[str]]] = [(0, []) for _ in range(jobs)]
  for n, _, fid in sorted(forms, key=lambda x: (-x[0], x[1])):
    i = min(range(jobs), key=lambda k: (parts[k][0], k))
    parts[i] = (parts[i][0] + n, parts[i][1] + [fid])
  ids = [fid for _, part in parts for fid in part]
  assert len(ids) == len(set(ids)) == len(forms), "a Form in two lists"
  return [p for p in parts if p[1]]


def _relay(stream, tag: str) -> None:
  for line in iter(stream.readline, b""):
    sys.stderr.write(f"[{tag}] {line.decode('utf-8', 'replace')}")
    sys.stderr.flush()


def main(argv: list[str] | None = None) -> int:
  a = argparse.ArgumentParser(description="build_doc_'s Forms in several docflow runs side by side")
  a.add_argument("--jobs", type=int, default=4)
  a.add_argument("--flow", default="src/flow.yml")
  a.add_argument("--stop-by", help="no Form started after this time (HH:MM), in every run")
  o = a.parse_args(argv)
  task = Path.cwd()
  parts = split(task, max(1, o.jobs))
  if not parts:
    print("jobs: no Forms to run (make list_all, then make input)", file=sys.stderr)
    return 2
  folder = task / "logs" / "jobs"
  folder.mkdir(parents=True, exist_ok=True)
  for old in folder.glob("part-*.txt"):
    old.write_text("")  # an earlier run's lists: emptied, not left to mislead
  procs = []
  for n, (pages, ids) in enumerate(parts, 1):
    lst = folder / f"part-{n}.txt"
    lst.write_text("\n".join(ids) + "\n", encoding="utf-8")
    cmd = [*shlex.split(DOCFLOW), "run", o.flow, "--files", str(lst), "--progress", "on",
           "--chunk-size", os.environ.get("DOCFLOW_CHUNK", "50"),
           *(["--stop-by", o.stop_by] if o.stop_by else [])]
    log = open(task / "logs" / f"info.{n}.log", "w", encoding="utf-8")
    print(f"jobs: job {n}: {len(ids)} Forms, {pages} pages ({lst.relative_to(task)}, logs/info.{n}.log)",
          file=sys.stderr)
    env = dict(os.environ)
    if env.get("DOCFLOW_DEFER"):  # the paid calls a run lists: a list each, never two runs writing one file
      env["DOCFLOW_DEFER"] = f"{env['DOCFLOW_DEFER']}.{n}"
    p = subprocess.Popen(cmd, stdout=log, stderr=subprocess.PIPE, env=env)
    t = threading.Thread(target=_relay, args=(p.stderr, f"job {n}"), daemon=True)
    t.start()
    procs.append((n, p, t, log))
  try:
    codes = {n: p.wait() for n, p, _, _ in procs}
  except KeyboardInterrupt:  # Ctrl+C reaches every run too (one process group); wait for them to stop
    for _, p, _, _ in procs:
      if p.poll() is None:
        p.send_signal(signal.SIGINT)
    for _, p, _, _ in procs:
      p.wait()
    print("jobs: stopped; make flow JOBS=... goes on from where they were", file=sys.stderr)
    return 130
  finally:
    for _, _, t, log in procs:
      t.join(timeout=5)
      log.close()
  for n, rc in codes.items():
    if rc > 1:
      print(f"jobs: job {n} stopped with an error ({rc}): see logs/info.{n}.log", file=sys.stderr)
    elif rc == 1:
      print(f"jobs: job {n}: some Forms failed (grep ERROR logs/info.{n}.log); the run after it tries them again",
            file=sys.stderr)
  return max(codes.values()) if max(codes.values()) > 1 else 0


if __name__ == "__main__":
  sys.exit(main())
