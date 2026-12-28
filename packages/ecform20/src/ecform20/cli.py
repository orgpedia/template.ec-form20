"""``ecform20 <command>``: a state's repository's programs (the template's spec §E2, §E6), run from inside it.

  list       import/pdfs.txt, the Forms to work on                         make list_all
  pull       the listed Forms (and the tasks' files) into LFS/              make pull_hf
  import     LFS/ into import/ and export/                                 make import
  push       import/pdfs/ and export/ into LFS/                            make push_hf (then uploaded)
  files      file ids for docflow run --files                              make ocr
  jobs       build_doc_ in several docflow runs side by side               make flow JOBS=4
  report     the arithmetic by election                                    make report
  csv        the votes as CSV files, csv/                                 make csv
  add        a fetch's new files taken in, read and checked               make add FROM=import/fetch/<name>
  layout     the repository made ready for check-in                       make export, scripts/checkin.sh
  sample     review lists for Studio                                       make sample
  unread     the Forms no flow has read yet, as the run scripts' lists    scripts/run/lists.sh
  migrate    mahform20_old moved into mah-form20, once (spec §E11)
  relayout   a repository made before December 20 moved to the form20/pslists layout, once
  crawl, register, download, pdfinfo, hfinfo, pack_crawl, push_archive, archive_metadata, push_wayback, check,
  status     the import part's programs (import/makefile)
"""

from __future__ import annotations

import importlib
import sys

COMMANDS = {"list": "listing", "pull": "pull", "import": "importer", "push": "push", "files": "files",
            "jobs": "jobs", "report": "report", "csv": "csvs", "sample": "sample", "layout": "layout", "add": "add", "unread": "unread", "migrate": "migrate", "relayout": "relayout"}


def main(argv: list[str] | None = None) -> int:
  argv = sys.argv[1:] if argv is None else argv
  if not argv or argv[0] in ("-h", "--help"):
    print(__doc__)
    return 0 if argv else 2
  cmd, rest = argv[0], argv[1:]
  if cmd in COMMANDS:
    return importlib.import_module(f"ecform20.{COMMANDS[cmd]}").main(rest) or 0
  from ecform20.imp import cli as imp
  if cmd in imp.PROGRAMS:
    return imp.main(argv) or 0
  print(f"ecform20: no command {cmd!r}\n{__doc__}", file=sys.stderr)
  return 2


if __name__ == "__main__":
  sys.exit(main())
