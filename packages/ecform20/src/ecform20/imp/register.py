"""``make register`` (a step of ``make crawl``): the manifests into urlinfos, and ``import/downloads.txt``, the sources still to download (import.md §I6).

The manifests (import/config/manifests/<election>.csv) are the publisher's listing, kept by a person (SPEC.md §F4.2).
Each row that is not skipped is a source under its record_key (``lib/keys.py``). Written: urlinfos only (§I3, one
writer a kind), with §I4's fields and the manifest's beside them:

* ``record_date``: the election's counting day (state.yml), set when the source is first registered and never
  changed after (§I4; SPEC.md §F4.3);
* ``first_seen_utc``: for a new source, the time this crawl fetched the row's listing page, else this run's time; a
  row brought from an older repository keeps its ``first_seen`` day (a date, §I4a);
* ``last_seen_utc``: this crawl's time; ``listed``: true while a manifest lists it.

A source no manifest lists any more is ``listed: false``. The earlier versions of record_keys.yml are sources too,
``listed: false``, with ``version_of``.
"""

from __future__ import annotations

from collections import Counter

from ecform20.imp.lib.elections import load_elections
from ecform20.imp.lib.infos import InfoStore, now_utc
from ecform20.imp.lib.keys import RecordKeys, election_of
from ecform20.imp.lib.manifests import PUBLISHER_FIELDS, keyed_rows, read_manifests
from ecform20.imp.lib.paths import Paths
from ecform20.imp.lib.runlog import RunLog


def write_pdfs_txt(store: InfoStore, paths: Paths, settings, max_attempts: int = 0, election: str | None = None) -> int:
    """The sources to download now (import/downloads.txt): <state>/<form>/<election>/<record_key>, a line each (§I2)."""
    limit = settings.attempts("download", max_attempts)
    lines = []
    for key in store.keys():
        if election and election_of(key) != election:
            continue
        if store.status("hfinfos", key) == "success" or store.status("downloadinfos", key) == "success":
            continue
        if store.row("downloadinfos", key).get("attempts", 0) >= limit:
            continue
        lines.append(f"{paths.state}/{paths.form}/{election_of(key)}/{key}")
    paths.pdfs_txt.parent.mkdir(parents=True, exist_ok=True)
    paths.pdfs_txt.write_text("".join(f"{line}\n" for line in sorted(lines)), encoding="utf-8")
    return len(lines)


def run(paths: Paths, settings, seen_at: dict[str, str] | None = None, crawl_time: str | None = None,
        max_attempts: int = 0, only: str | None = None) -> Counter:
    """``seen_at``: listing page URL → the time this crawl fetched it; ``only``: one election (ELECTION=)."""
    elections = load_elections(paths.config)
    record_keys = RecordKeys(paths.config, paths.state)
    rows = read_manifests(paths.manifests, elections)
    if only:
        rows = [r for r in rows if r.election == only]
    keyed, left = keyed_rows(rows, record_keys)
    store = InfoStore(paths).load(kinds=("urlinfos", "downloadinfos", "hfinfos"))
    log = RunLog(paths.logs, "register")
    ts = crawl_time or now_utc()
    seen_at = seen_at or {}
    counts: Counter = Counter(rows=len(rows))
    for row, why in left:
        counts["left out: " + why.split(":")[0]] += 1
        log.event("left out", manifest=row.election, line=row.line, why=why)

    listed_now: set[str] = set()
    for key, row in sorted(keyed.items()):
        election = elections[row.election]
        listed_now.add(key)
        old = store.get("urlinfos", key)
        url = dict(old) if old else {
            "record_key": key, "record_date": election.counted_on, "version_of": None,
            "first_seen_utc": row["first_seen"] or seen_at.get(row["source_page"]) or ts,
        }
        if old and old.get("record_date") != election.counted_on:
            counts["counted_on differs from record_date (check lists it)"] += 1
            log.event("record_date kept", record_key=key, record_date=old.get("record_date"),
                      counted_on=election.counted_on)
        url.update({"source_url": row["url"], "last_seen_utc": ts, "listed": True, "election": row.election,
                    **{f: row[f] for f in PUBLISHER_FIELDS}})
        if url != old:
            store.put("urlinfos", url)
            counts["new" if old is None else "seen again, changed"] += 1
            if old is None:
                log.event("new", record_key=key, election=row.election)
        else:
            counts["seen again"] += 1

    for key, entry in record_keys.earlier_versions.items():
        election = elections[election_of(key)]
        old = store.get("urlinfos", key)
        url = dict(old) if old else {"record_key": key, "record_date": election.counted_on,
                                     "first_seen_utc": entry.get("first_seen") or ts, "last_seen_utc": None}
        url.update({"source_url": entry["source_url"], "listed": False, "version_of": entry["version_of"],
                    "election": election.code, "source_page": entry.get("source_page", ""),
                    "note": entry.get("note", "")})
        for field in ("district", "ac_no", "ac_name", "pc_no", "pc_name"):
            url.setdefault(field, (store.get("urlinfos", entry["version_of"]) or {}).get(field, ""))
        if url != old:
            store.put("urlinfos", url)
            counts["earlier versions: new or changed"] += 1
        listed_now.add(key)

    for key in store.keys():
        url = store.get("urlinfos", key)
        if only and election_of(key) != only:
            continue
        if key not in listed_now and url.get("listed"):
            store.put("urlinfos", {**url, "listed": False})
            counts["no longer in a manifest: listed false"] += 1
            log.event("no longer listed", record_key=key)
    counts["files written"] = store.save()
    counts["pdfs.txt lines"] = write_pdfs_txt(store, paths, settings, max_attempts, only)
    log.close(counts)
    return counts
