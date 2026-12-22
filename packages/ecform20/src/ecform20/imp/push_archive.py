"""``make push_archive`` and ``make archive_metadata``: archive.org's copy of each source (import.md §I6, §I7a).

One item a source, ``in.elections.<record_key>`` (``archive.identifier_prefix`` and the key, SPEC.md §F4.4), with the
metadata of SPEC.md §F4.7: two topics (``Election Form 20`` and the election), and the rest in the item's fields, all
from urlinfos, so an item is made the day its source is downloaded. Off while ``archive.enabled`` is false.

A source is uploaded when it was downloaded (a valid file), is not on archive.org yet, has had fewer tries than
``archive_attempts``, and was not tried today. Oldest first; ``MAX=55`` for the first run. A file is read here
(``import/pdfs/``) or from the dataset's local copy (``LFS/ec-form20/pdfs/``, brought by the makefile's ``hf download``
of the paths ``--list-missing`` prints), never from the publisher again (§I7b).

``archive_metadata`` (``--update-metadata``) sends the metadata again to the items whose metadata changed: the Wayback
URL added, the collection moved from ``opensource`` to the requested one. Needs IA_ACCESS_KEY and IA_SECRET_KEY (.env).
"""

from __future__ import annotations

import hashlib
import html
import json
import os
from collections import Counter
from pathlib import Path

from ecform20.imp.lib.dates import next_day_utc
from ecform20.imp.lib.elections import Election, load_elections
from ecform20.imp.lib.hashes import to_hex
from ecform20.imp.lib.infos import InfoStore, now_utc
from ecform20.imp.lib.keys import election_of
from ecform20.imp.lib.paths import Paths
from ecform20.imp.lib.runlog import Budget, RunLog

TOPIC = "Election Form 20"


def names_of(state: str) -> tuple[dict, dict]:
    """(houses, publishers) as archive.org's fields name them, for a state (its name from state.yml)."""
    houses = {"assembly": f"{state} Legislative Assembly", "lok_sabha": "Lok Sabha"}
    publishers = {"ceo": f"Chief Electoral Officer, {state}", "sec": f"{state} State Election Commission"}
    return houses, publishers
LANGUAGE = "eng"


def identifier(settings, key: str) -> str:
    return f"{settings.ar('identifier_prefix', 'in.elections.')}{key}"


def constituency(url: dict) -> str:
    return f"{url.get('ac_no', '')}-{url.get('ac_name', '')}".strip("-")


def make_title(url: dict, election: Election) -> str:
    title = f"Form 20, {election.topic}: {constituency(url)}"
    if election.house == "lok_sabha" and url.get("pc_no"):
        title += f" (Assembly segment of {url['pc_no']}-{url.get('pc_name', '')})"
    if url.get("version_of"):
        title += " (earlier version)"
    return title


def build_metadata(settings, key: str, url: dict, dl: dict, wb: dict, election: Election,
                   state: str = "Maharashtra") -> dict:
    HOUSES, PUBLISHERS = names_of(state)
    title = make_title(url, election)
    wayback_url = wb.get("archive_url", "") if wb.get("status") == "success" else ""
    segment = election.house == "lok_sabha"
    officer = "Assistant Returning Officer" if segment else "Returning Officer"
    publisher = (f"District Election Officer, {url.get('district')}" if election.publisher == "district"
                 else PUBLISHERS.get(election.publisher, ""))
    dataset_file = f"hf:{settings.dataset}/pdfs/{key.split('.')[0]}/{election.code}.zip/{key}.{dl.get('format') or 'pdf'}"

    def row(label, value):
        return f'<tr><td style="vertical-align: top"><b>{label}</b>:&nbsp;</td><td style="vertical-align: top">{value}</td></tr>'

    def link(href):
        return f'<a href="{html.escape(href)}">{html.escape(href)}</a>'

    rows = [row("Election", html.escape(election.topic)), row("Constituency", html.escape(constituency(url)))]
    if segment and url.get("pc_no"):
        rows.append(row("Parliamentary constituency", html.escape(f"{url['pc_no']}-{url.get('pc_name', '')}")))
    rows.append(row("District", html.escape(url.get("district") or "")))
    rows.append(row("Counting day", html.escape(url["record_date"])))
    if url.get("source_url"):
        rows.append(row("Source URL", link(url["source_url"])))
    if url.get("source_page"):
        rows.append(row("Source page", link(url["source_page"])))
    if wayback_url:
        rows.append(row("Wayback URL", f'<a href="{html.escape(wayback_url)}">web.archive.org</a>'))
    if url.get("version_of"):
        rows.append(row("Note", f"An earlier version, replaced by the publisher; the current one is "
                                f"{html.escape(identifier(settings, url['version_of']))}"))
    description = (f"<p>{html.escape(title)}. Form 20, the final result sheet of an election: the votes of each "
                   f"candidate at each polling station of the constituency, as published by "
                   f"{html.escape(publisher or 'the publisher')}.</p>\n<table>\n" + "\n".join(rows) + "\n</table>")
    metadata = {
        "collection": settings.ar("collection", "opensource"), "mediatype": "texts", "title": title,
        "subject": [TOPIC, election.topic], "election": election.topic,
        "house": HOUSES.get(election.house, election.body), "state": state, "constituency": constituency(url),
        "parliamentary_constituency": f"{url['pc_no']}-{url.get('pc_name', '')}" if segment and url.get("pc_no") else "",
        "district": url.get("district") or "", "date": url["record_date"],
        "creator": f"{officer}, {constituency(url)}", "publisher": publisher, "language": LANGUAGE,
        "source": url.get("source_url") or "", "source_page": url.get("source_page") or "",
        "external-identifier": dataset_file, "sha1": to_hex(dl.get("sha1")) or "", "record_key": key,
        "wayback_url": wayback_url, "description": description,
    }
    return {k: v for k, v in metadata.items() if v}


def metadata_hash(metadata: dict) -> str:
    return hashlib.sha1(json.dumps(metadata, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def select(store: InfoStore, limit: int, only: str | None = None) -> list[str]:
    now, chosen = now_utc(), []
    for key in store.keys():
        if only and election_of(key) != only:
            continue
        if store.status("downloadinfos", key) != "success" or store.status("archiveinfos", key) in ("success", "rejected"):
            continue
        ar = store.row("archiveinfos", key)
        if ar.get("attempts", 0) >= limit or (ar.get("next_attempt_after_utc") or "") > now:
            continue
        chosen.append(key)
    chosen.sort(key=lambda k: (store.get("urlinfos", k)["record_date"], k))
    return chosen


def local_file(paths: Paths, url: dict, dl: dict, key: str) -> Path | None:
    """The file here (import/pdfs/), else loose in LFS/, else taken out of its election's zip in LFS/ into
    import/pdfs/ (checked against its SHA-1)."""
    ext = dl.get("format") or "pdf"
    for path in (paths.pdf(url["record_date"], key, ext), paths.lfs_pdf(url["record_date"], key, ext)):
        if path.exists():
            return path
    zp = paths.lfs_zip(key, ext)
    if zp.exists():
        import zipfile

        from ecform20.imp.lib.hashes import sha1_b32_bytes
        try:
            with zipfile.ZipFile(zp) as z:
                data = z.read(f"{key}.{ext}")
        except (KeyError, zipfile.BadZipFile):
            return None
        if dl.get("sha1") and sha1_b32_bytes(data) != dl["sha1"]:
            return None
        dest = paths.pdf(url["record_date"], key, ext)
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(data)
        return dest
    return None


def run(paths: Paths, settings, only: str | None = None, max_records: int = 0, budget_seconds: float = 0,
        max_attempts: int = 0, dry_run: bool = False, update_metadata: bool = False,
        list_missing: bool = False) -> Counter:
    store = InfoStore(paths).load(kinds=("urlinfos", "downloadinfos", "waybackinfos", "archiveinfos"))
    elections = load_elections(paths.config)
    from ecform20.state import load_state
    state_name = load_state(paths.root).name
    limit = settings.attempts("archive", max_attempts)
    keys = select(store, limit, only)
    if max_records:
        keys = keys[:max_records]
    if list_missing:
        for key in keys:
            url, dl = store.get("urlinfos", key), store.get("downloadinfos", key)
            if not local_file(paths, url, dl, key):
                print(paths.zip_rel(key, ext=dl.get("format") or "pdf"))
        return Counter()
    counts: Counter = Counter(selected=len(keys))
    if not settings.archive_enabled:
        print("push_archive: off (archive.enabled: false in import/config/settings.yml); nothing sent", flush=True)
        return counts
    if update_metadata:
        keys = [k for k in store.keys() if store.status("archiveinfos", k) == "success"]
    print(f"push_archive: {len(keys)} {'items to check' if update_metadata else 'sources to upload'}", flush=True)
    if dry_run or not keys:
        return counts
    import internetarchive as ia
    from dotenv import load_dotenv

    load_dotenv(paths.root / ".env")
    access, secret = os.environ.get("IA_ACCESS_KEY", ""), os.environ.get("IA_SECRET_KEY", "")
    if not access or not secret:
        raise SystemExit("IA_ACCESS_KEY and IA_SECRET_KEY are needed (.env)")
    budget, log = Budget(budget_seconds), RunLog(paths.logs, "archive_metadata" if update_metadata else "push_archive")

    def metadata_of(key: str) -> dict:
        return build_metadata(settings, key, store.get("urlinfos", key), store.get("downloadinfos", key),
                              store.row("waybackinfos", key), elections[election_of(key)], state_name)

    if update_metadata:
        for done, key in enumerate(keys, 1):
            if budget.spent():
                counts["left for the next run (budget spent)"] = len(keys) - done + 1
                break
            ar, metadata = store.row("archiveinfos", key), metadata_of(key)
            if metadata_hash(metadata) == ar.get("metadata_sha1"):
                continue
            r = ia.modify_metadata(ar["identifier"], metadata, access_key=access, secret_key=secret)
            if r.status_code == 200 or "no changes" in r.text.lower():
                ar.update(metadata_sha1=metadata_hash(metadata), collection=metadata["collection"],
                          updated_at_utc=now_utc())
                store.put("archiveinfos", ar)
                counts["metadata updated"] += 1
            else:
                counts["metadata failed"] += 1
                log.event("metadata failed", record_key=key, error=r.text[:200])
            if done % 25 == 0:
                store.save()
        counts["files written"] = store.save()
        log.close(counts)
        return counts

    failures_in_a_row = 0
    for done, key in enumerate(keys, 1):
        if budget.spent():
            counts["left for the next run (budget spent)"] = len(keys) - done + 1
            break
        url, dl = store.get("urlinfos", key), store.get("downloadinfos", key)
        ar = store.row("archiveinfos", key)
        item = identifier(settings, key)
        ts = now_utc()
        ar.update(identifier=item, attempts=ar.get("attempts", 0) + 1, updated_at_utc=ts, next_attempt_after_utc=None)
        path = local_file(paths, url, dl, key)
        try:
            if path is None:
                raise RuntimeError("the file is neither here nor in LFS/: run `make push_archive` (it fetches them)")
            metadata = metadata_of(key)
            responses = ia.upload(item, files={f"{key}.{dl.get('format') or 'pdf'}": str(path)}, metadata=metadata,
                                  access_key=access, secret_key=secret, checksum=True, retries=5, retries_sleep=30,
                                  validate_identifier=True)
            bad = [r for r in responses if r.status_code not in (200, None)]  # None: already there, same MD5
            if bad:
                raise RuntimeError(f"HTTP {bad[0].status_code}: {bad[0].text[:200]}")
            ar.update(status="success", error="", collection=metadata["collection"], sha1=dl.get("sha1"),
                      archive_url=f"https://archive.org/details/{item}", metadata_sha1=metadata_hash(metadata),
                      uploaded_at_utc=ts)
            counts["uploaded"] += 1
            failures_in_a_row = 0
        except Exception as exc:  # one source never stops the run
            ar.update(status="failed", error=str(exc)[:300], next_attempt_after_utc=next_day_utc())
            counts["failed"] += 1
            failures_in_a_row += 1
        store.put("archiveinfos", ar)
        store.save()
        log.event("try", record_key=key, status=ar["status"], error=ar.get("error"))
        print(f"[{done}/{len(keys)}] {item}: {ar['status']} {ar.get('error') or ''}", flush=True)
        if failures_in_a_row >= settings.circuit_breaker:
            counts["stopped: the service failed in a row"] += 1
            break
    counts["files written"] = store.save()
    log.close(counts)
    return counts
