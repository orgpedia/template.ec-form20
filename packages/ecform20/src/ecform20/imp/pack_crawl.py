"""``pack_crawl`` (a step of ``make push_hf``): the crawl runs of each month as ``crawl/<state>/<form>/<YYYY-MM>.zip`` (import.md §I5).

Written into ``LFS/ec-form20/crawl/<state>/<form>/``, for ``push_hf`` to send: the evidence of what the publishers listed, and when.
Stored, not compressed again; names sorted, times fixed, so the same runs make the same bytes and an unchanged month
is not uploaded again. Prints the zips it wrote.
"""

from __future__ import annotations

import zipfile
from collections import defaultdict
from pathlib import Path

from ecform20.imp.lib.paths import Paths

FIXED_TIME = (2026, 1, 1, 0, 0, 0)


def run(paths: Paths) -> list[Path]:
    months: dict[str, list[Path]] = defaultdict(list)
    for run_dir in sorted(p for p in paths.crawl.glob("*") if p.is_dir()):
        month = run_dir.name[:7]
        months[month].extend(sorted(f for f in run_dir.rglob("*") if f.is_file()))
    written = []
    for month, files in sorted(months.items()):
        dest = paths.lfs / "crawl" / paths.state / paths.form / f"{month}.zip"
        dest.parent.mkdir(parents=True, exist_ok=True)
        part = dest.with_name(dest.name + ".part")
        with zipfile.ZipFile(part, "w", zipfile.ZIP_STORED) as z:
            for f in sorted(files, key=lambda p: p.relative_to(paths.crawl).as_posix()):
                info = zipfile.ZipInfo(f.relative_to(paths.crawl).as_posix(), FIXED_TIME)
                z.writestr(info, f.read_bytes())
        if dest.exists() and dest.read_bytes() == part.read_bytes():
            part.unlink()
            continue
        part.replace(dest)
        written.append(dest)
        print(dest)
    return written
