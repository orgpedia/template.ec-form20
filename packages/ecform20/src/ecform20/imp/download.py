"""``make download``: the sources in neither the dataset nor here (import.md §I6, §I7); the one writer of downloadinfos.

A source is fetched when it is not on the dataset, not downloaded, has had fewer tries than ``download_attempts``
(``--max-attempts`` for one run), and was not tried today. ``--election``: one election's. Newest first.

**From the publisher:** a random pause; the URL as listed, through its host's client (``lib/http.py``); if that fails,
one second go after ``second_go_pause_seconds``. Every try counts, whatever its outcome, and the source waits for the
next day.

**From a folder** (``--from <folder>``, ``make download FROM=../maheci``; SPEC.md §F4.5): the file the source's
manifest row names in ``local_file``, under the folder, in place of the publisher. Used for the files an older
repository downloaded (maheci) and for files a person is given. Its download time and the URL that answered are
taken from the ``download_log.csv`` of the file's top folder when it has one (maheci's: the time in India's,
made UTC); else the file's own day, as a date (the day first seen, when the file's day is impossible). A source
whose file is not in the folder is left for the publisher.

**Every file is opened before it is kept** (§I7 rule 4, §I4a): its type from its first bytes (``format``); a PDF must
open with pypdfium2 and have a page, an image must have a size, a Word file must be one. ``pdf_check`` is ``valid``,
``empty`` or ``corrupt``. Only a valid file is kept, as ``import/pdfs/<state>/<election>/<key>.<ext>`` (through ``.part``); an
empty or corrupt one is not kept, its try is failed (from a folder: no try is counted, and the publisher's turn
comes). Infos saved every 50 sources; ten failures in a row (other than a 404) and the run stops.
"""

from __future__ import annotations

import csv
import io
import time
import zipfile
from collections import Counter
from pathlib import Path

from ecform20.imp.lib.dates import file_date, ist_to_utc, next_day_utc
from ecform20.imp.lib.elections import load_elections
from ecform20.imp.lib.hashes import sha1_b32_bytes
from ecform20.imp.lib.http import Fetcher
from ecform20.imp.lib.infos import InfoStore, now_utc
from ecform20.imp.lib.keys import RecordKeys, election_of
from ecform20.imp.lib.manifests import keyed_rows, read_manifests
from ecform20.imp.lib.paths import Paths
from ecform20.imp.lib.runlog import Budget, RunLog

SAVE_EVERY = 50


def sniff(content: bytes) -> str | None:
    """The file's type from its first bytes: pdf, jpg, png, tif, docx, doc; None if none of them."""
    head = content[:8]
    if b"%PDF-" in content[:1024]:
        return "pdf"
    if head[:3] == b"\xff\xd8\xff":
        return "jpg"
    if head[:8] == b"\x89PNG\r\n\x1a\n":
        return "png"
    if head[:4] in (b"II*\x00", b"MM\x00*"):
        return "tif"
    if head[:4] == b"PK\x03\x04":
        return "docx"
    if head[:8] == b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1":
        return "doc"
    return None


def check_bytes(content: bytes) -> tuple[str, str | None, str]:
    """(pdf_check: valid | empty | corrupt, format, detail)."""
    if not content:
        return "empty", None, "0 bytes"
    fmt = sniff(content)
    if fmt is None:
        return "corrupt", None, "not a PDF, an image or a Word file"
    try:
        if fmt == "pdf":
            import pypdfium2 as pdfium

            pdf = pdfium.PdfDocument(content)
            try:
                return ("valid", fmt, "") if len(pdf) > 0 else ("empty", fmt, "no pages")
            finally:
                pdf.close()
        if fmt in ("jpg", "png", "tif"):
            from PIL import Image  # optional: without Pillow an image is taken on its first bytes

            with Image.open(io.BytesIO(content)) as image:
                return ("valid", fmt, "") if image.size[0] and image.size[1] else ("empty", fmt, "no size")
        if fmt == "docx":
            with zipfile.ZipFile(io.BytesIO(content)) as z:
                return ("valid", fmt, "") if "word/document.xml" in z.namelist() else ("corrupt", fmt, "not Word")
        return "valid", fmt, ""
    except ImportError:
        return "valid", fmt, "taken on its first bytes"
    except Exception as exc:  # it does not open: corrupt
        return "corrupt", fmt, f"does not open: {type(exc).__name__}: {exc}"[:200]


def select(store: InfoStore, limit: int, only: str | None = None, now: str | None = None) -> list[str]:
    now = now or now_utc()
    chosen = []
    for key in store.keys():
        if only and election_of(key) != only:
            continue
        if store.status("hfinfos", key) == "success" or store.status("downloadinfos", key) == "success":
            continue
        dl = store.row("downloadinfos", key)
        if dl.get("attempts", 0) >= limit or (dl.get("next_attempt_after_utc") or "") > now:
            continue
        chosen.append(key)
    chosen.sort(key=lambda k: (store.get("urlinfos", k).get("record_date") or "", k), reverse=True)
    return chosen


def keep(paths: Paths, store: InfoStore, key: str, content: bytes, fmt: str) -> Path:
    dest = paths.pdf(store.get("urlinfos", key)["record_date"], key, fmt)
    dest.parent.mkdir(parents=True, exist_ok=True)
    part = dest.with_name(dest.name + ".part")
    part.write_bytes(content)
    part.replace(dest)
    return dest


# -- from a folder
def old_logs(folder: Path) -> dict[tuple[str, str], dict]:
    """maheci's download_log.csv of each top folder: (top folder, file) → its last ``ok`` row."""
    out: dict[tuple[str, str], dict] = {}
    for log in sorted(folder.glob("*/download_log.csv")):
        with log.open(newline="", encoding="utf-8") as handle:
            for row in csv.DictReader(handle):
                if row.get("status") == "ok":
                    out[(log.parent.name, row["file"])] = row
    return out


def fallback_date(path: Path, row, store: InfoStore, key: str) -> str:
    """A file with no download record: its own day, unless that is before the election was counted (a file out of a
    zip carries 1979-12-31), then the day the source was first seen; a date either way (§I4a)."""
    day = file_date(path)
    if day >= store.get("urlinfos", key)["record_date"]:
        return day
    return row["first_seen"] or (store.get("urlinfos", key).get("first_seen_utc") or "")[:10]


def from_folder(paths: Paths, settings, folder: Path, keys: list[str], store: InfoStore, log: RunLog,
                counts: Counter) -> None:
    elections = load_elections(paths.config)
    keyed, _ = keyed_rows(read_manifests(paths.manifests, elections), RecordKeys(paths.config, paths.state))
    logs = old_logs(folder)
    for done, key in enumerate(keys, 1):
        row = keyed.get(key)
        local = row["local_file"] if row else ""
        path = folder / local if local else None
        if not path or not path.is_file():
            counts["not in the folder: left for the publisher"] += 1
            continue
        content = path.read_bytes()
        check, fmt, detail = check_bytes(content)
        dl = store.row("downloadinfos", key)
        top, _, rest = local.partition("/")
        old = logs.get((top, rest))
        ts = now_utc()
        dl.update(pdf_check=check, format=fmt, size=len(content), sha1=sha1_b32_bytes(content),
                  from_folder=f"{folder.resolve().name}/{local}", updated_at_utc=ts)
        if check == "valid":
            keep(paths, store, key, content, fmt)
            dl.update(status="success", error="", attempts=dl.get("attempts", 0) + 1, next_attempt_after_utc=None,
                      http_status=200 if old else None, url_fetched=(old or {}).get("url") or store.get("urlinfos", key)["source_url"],
                      downloaded_at_utc=ist_to_utc(old["time"]) if old else fallback_date(path, row, store, key))
            counts["taken from the folder"] += 1
        else:
            dl.update(status="failed", error=f"{check} in {folder.resolve().name}: {detail}")
            counts[f"in the folder but {check}: not kept"] += 1
        store.put("downloadinfos", dl)
        log.event("from folder", record_key=key, pdf_check=check, local_file=local)
        if done % SAVE_EVERY == 0:
            store.save()
            print(f"[{done}/{len(keys)}] {key}", flush=True)


# -- from the publisher
def from_publisher(paths: Paths, settings, keys: list[str], store: InfoStore, log: RunLog, counts: Counter,
                   limit: int, budget: Budget) -> None:
    fetcher = Fetcher(settings)
    failures_in_a_row = 0
    try:
        for done, key in enumerate(keys, 1):
            if budget.spent():
                counts["left for the next run (budget spent)"] = len(keys) - done + 1
                break
            url = store.get("urlinfos", key)
            if not url.get("source_url"):
                counts["no URL (a file given by hand): FROM= brings it"] += 1
                continue
            dl = store.row("downloadinfos", key)
            status, content, error, answered = fetcher.fetch(url["source_url"])
            if not (status == 200 and content is not None) and status != 404:
                time.sleep(settings.second_go_pause_seconds)
                status, content, error, answered = fetcher.fetch(url["source_url"])
            ts = now_utc()
            dl.update(attempts=dl.get("attempts", 0) + 1, http_status=status, url_fetched=answered,
                      next_attempt_after_utc=None, updated_at_utc=ts)
            kept = False
            if status == 200 and content is not None:
                check, fmt, detail = check_bytes(content)
                dl.update(pdf_check=check, format=fmt, size=len(content), sha1=sha1_b32_bytes(content))
                if check == "valid":
                    keep(paths, store, key, content, fmt)
                    dl.update(status="success", error="", downloaded_at_utc=ts, from_folder=None)
                    kept = True
                else:
                    error = f"{check}: {detail}"   # not kept (§I7 rule 4)
            if kept:
                counts["downloaded"] += 1
                outcome = f"ok {len(content) // 1024} KB"
            else:
                dl.update(status="failed", error=error, next_attempt_after_utc=next_day_utc())
                counts["failed"] += 1
                counts[f"failed: {error[:40]}"] += 1
                outcome = f"failed: {error}"
            failures_in_a_row = 0 if status in (200, 404) else failures_in_a_row + 1
            store.put("downloadinfos", dl)
            log.event("try", record_key=key, outcome=outcome, attempts=dl["attempts"])
            print(f"[{done}/{len(keys)}] {key}: {outcome} (try {dl['attempts']} of {limit})", flush=True)
            if done % SAVE_EVERY == 0:
                store.save()
            if failures_in_a_row >= settings.circuit_breaker:
                counts["stopped: the sites failed in a row"] += 1
                print(f"download: {failures_in_a_row} failures in a row; stopping", flush=True)
                break
    finally:
        fetcher.close()


def run(paths: Paths, settings, only: str | None = None, max_records: int = 0, budget_seconds: float = 0,
        max_attempts: int = 0, dry_run: bool = False, folder: Path | None = None) -> Counter:
    store = InfoStore(paths).load(kinds=("urlinfos", "downloadinfos", "hfinfos"))
    limit = settings.attempts("download", max_attempts)
    keys = select(store, limit, only)
    if max_records:
        keys = keys[:max_records]
    counts: Counter = Counter(selected=len(keys))
    where = f"from {folder}" if folder else "from the publishers"
    print(f"download: {len(keys)} sources {where}, newest first, fewer than {limit} tries", flush=True)
    if dry_run or not keys:
        return counts
    log = RunLog(paths.logs, "download")
    if folder:
        if not Path(folder).is_dir():
            raise SystemExit(f"download: no folder {folder}")
        from_folder(paths, settings, Path(folder), keys, store, log, counts)
    else:
        from_publisher(paths, settings, keys, store, log, counts, limit, Budget(budget_seconds))
    counts["files written"] = store.save()
    from ecform20.imp.register import write_pdfs_txt

    counts["pdfs.txt lines"] = write_pdfs_txt(store, paths, settings, max_attempts, only)
    log.close(counts)
    return counts

