"""``ecform20 <program> [options]``, the import part's programs: one a make target (import.md §I2, §I6).

Run from a state's repository (import/makefile does). Every program reads state.yml and import/config/. The state is
the one domain; ``--election`` narrows a program to one election (``ELECTION=``).
"""

from __future__ import annotations

import argparse
import sys
from datetime import datetime, timezone
from pathlib import Path

from ecform20.imp.lib.paths import Paths
from ecform20.imp.lib.settings import load_settings


def _print_counts(title: str, counts) -> None:
    print(title)
    for key, value in sorted(counts.items()):
        print(f"  {key}: {value}")


def _common(p: argparse.ArgumentParser, tries: bool = True) -> None:
    p.add_argument("--election", help="only this election's sources (a code of state.yml)")
    p.add_argument("--max", type=int, default=0, help="at most this many sources (0: all)")
    p.add_argument("--budget", type=float, default=0, help="seconds; no new work started after them (0: no limit)")
    if tries:
        p.add_argument("--max-attempts", type=int, default=0, help="this run's limit of tries (0: settings.yml's)")
        p.add_argument("--dry-run", action="store_true")


PROGRAMS = ("crawl", "register", "download", "pdfinfo", "hfinfo", "pack_crawl", "push_archive", "archive_metadata",
            "push_wayback", "check", "status", "take_pslists", "take_downloads")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="ecform20", description=__doc__)
    parser.add_argument("--root", default=None, type=Path, help="the repository's top (default: the nearest with state.yml)")
    sub = parser.add_subparsers(dest="program", required=True)

    p = sub.add_parser("crawl", help="the listing pages the manifests name, then register")
    p.add_argument("--election")
    p.add_argument("--no-pages", action="store_true", help="register without fetching the pages")
    p.add_argument("--max-attempts", type=int, default=0)

    p = sub.add_parser("register", help="the manifests into urlinfos; import/downloads.txt")
    p.add_argument("--election")
    p.add_argument("--max-attempts", type=int, default=0)

    p = sub.add_parser("download", help="the missing sources, from the publishers or --from a folder")
    _common(p)
    p.add_argument("--from", dest="folder", type=Path, help="take each source's local_file from this folder")

    p = sub.add_parser("pdfinfo", help="measure the PDFs here")
    _common(p, tries=False)
    p.add_argument("--force", action="store_true")
    p.add_argument("--workers", type=int, default=1)

    p = sub.add_parser("hfinfo", help="hfinfos from the form's index (LFS/ec-form20/pdfs/<state>/form20/<state>_form20_index.tsv)")
    p.add_argument("--prune", action="store_true", help="remove the files here that are on the dataset")

    sub.add_parser("pack_crawl", help="the crawl runs as LFS/ec-form20/crawl/<state>/form20/<YYYY-MM>.zip")

    p = sub.add_parser("push_archive", help="archive.org items for the sources")
    _common(p)
    p.add_argument("--list-missing", action="store_true", help="print the dataset's zips of the files not here")

    p = sub.add_parser("archive_metadata", help="archive.org items' metadata sent again where it changed")
    _common(p)

    p = sub.add_parser("push_wayback", help="Save Page Now for the sources' URLs")
    _common(p)
    p.add_argument("--check", action="store_true", help="ask the Wayback Machine's index first")
    p.add_argument("--force", action="store_true", help="send again today the sources tried today")

    p = sub.add_parser("check", help="the infos checked; report in import/logs/")
    p.add_argument("--report", type=Path)

    sub.add_parser("status", help="the README's table")

    p = sub.add_parser("take_downloads", help="a state's downloads (Form 20s, polling-station lists) laid out")
    p.add_argument("--from", dest="folder", required=True, type=Path, help="<data_ec_form20>/<code>form20/data")
    p.add_argument("--files", default="clone", choices=("clone", "copy", "link", "none"),
                   help="how the files get here (clone: APFS clones on a Mac, no disk used)")
    p.add_argument("--hash", action="store_true", help="each file's SHA-1 into downloadinfos")

    p = sub.add_parser("take_pslists", help="the lists of polling stations a downloader saved, laid out (pslists)")
    p.add_argument("--from", dest="folder", required=True, type=Path, help="the downloader's folder (metadata.json)")
    p.add_argument("--election", required=True, help="the election the lists are of (ae-2024)")
    p.add_argument("--lang", default="en", help="the lists' language: en or mr")

    args = parser.parse_args(argv)
    if args.root is None:
        from ecform20.state import find_root
        args.root = find_root()
    settings = load_settings(args.root / "import" / "config")
    paths = Paths.of(args.root, settings)
    prog = args.program
    if prog == "crawl":
        from ecform20.imp import crawl
        _print_counts("crawl", crawl.run(paths, settings, not args.no_pages, args.election, args.max_attempts))
    elif prog == "register":
        from ecform20.imp import register
        _print_counts("register", register.run(paths, settings, max_attempts=args.max_attempts, only=args.election))
    elif prog == "download":
        from ecform20.imp import download
        _print_counts("download", download.run(paths, settings, args.election, args.max, args.budget,
                                               args.max_attempts, args.dry_run, args.folder))
    elif prog == "pdfinfo":
        from ecform20.imp import pdfinfo
        _print_counts("pdfinfo", pdfinfo.run(paths, args.election, args.max, args.budget, args.force, args.workers))
    elif prog == "hfinfo":
        from ecform20.imp import hfinfo
        _print_counts("hfinfo", hfinfo.run(paths, args.prune))
    elif prog == "pack_crawl":
        from ecform20.imp import pack_crawl
        pack_crawl.run(paths)
    elif prog in ("push_archive", "archive_metadata"):
        from ecform20.imp import push_archive
        counts = push_archive.run(paths, settings, args.election, args.max, args.budget, args.max_attempts,
                                  args.dry_run, update_metadata=prog == "archive_metadata",
                                  list_missing=getattr(args, "list_missing", False))
        if not getattr(args, "list_missing", False):
            _print_counts(prog, counts)
    elif prog == "push_wayback":
        from ecform20.imp import push_wayback
        _print_counts("push_wayback", push_wayback.run(paths, settings, args.election, args.max, args.budget,
                                                       args.max_attempts, args.dry_run, args.check, args.force))
    elif prog == "check":
        from ecform20.imp import check
        problems, report = check.run(paths, settings)
        path = args.report or paths.logs / f"check-{datetime.now(timezone.utc):%Y-%m-%dT%H%M}.md"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(report, encoding="utf-8")
        print(report.split("\n## By election")[0])
        print(report[report.index("## By election"):])
        print(f"report: {path}")
        return 1 if problems else 0
    elif prog == "take_downloads":
        from ecform20.imp import take_downloads
        _print_counts("take_downloads", take_downloads.run(args.root, args.folder.expanduser(), args.files, args.hash))
    elif prog == "take_pslists":
        from ecform20.imp import take_pslists
        _print_counts("take_pslists", take_pslists.run(args.root, args.folder.expanduser().resolve(), args.election,
                                                       args.lang))
    elif prog == "status":
        from ecform20.imp import status
        _print_counts("status", status.run(paths))
    return 0


if __name__ == "__main__":
    sys.exit(main())
