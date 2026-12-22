"""``make check_import``: the infos against each other, the files here and the config; what a person must decide (§I6).

**Problems** (the run fails on any), as import.md §I11 says ``import_check`` will check (not built yet, so this is the
repository's own until it is): urlinfos' shared fields; keys of the form ``mah.<election>.<unit>.form20``, of an
election of state.yml; a source's ``record_date`` its election's counting day, and its lines in that year's
files; a line in a kind for a source with no urlinfo; a status not of §I3, or in a kind it does not belong to; a
SHA-1 not in base32; a source downloaded whose file is neither here nor on the dataset; a file here of no source, or
not named ``<record_key>.<ext>``; anything in ``import/pdfs/`` tracked by git.

**For a person** (listed, not failures): rows of the manifests left out, with why; sources past their limit of tries,
by service; sources the publisher answers with 404; files a folder had but that were not valid; and by election, the
constituencies with no valid Form 20 (a file of several constituencies covers each of them).

The report, by election, is written to ``import/logs/check-<time>.md``.
"""

from __future__ import annotations

import subprocess
from collections import Counter, defaultdict

from ecform20.imp.lib.elections import load_elections
from ecform20.imp.lib.hashes import B32_SHA1_RE
from ecform20.imp.lib.infos import KINDS, STATUS_KINDS, STATUSES, URL_FIELDS, InfoStore
from ecform20.imp.lib.keys import KEY_RE, RecordKeys, constituencies_of, election_of
from ecform20.imp.lib.manifests import keyed_rows, read_manifests
from ecform20.imp.lib.paths import Paths

COLUMNS = ("sources", "downloaded", "on_hf", "here", "missing", "on_archive", "on_wayback")
SERVICES = {"download": "downloadinfos", "wayback": "waybackinfos", "archive": "archiveinfos"}


def where_is_file(store: InfoStore, paths: Paths, key: str) -> str:
    if store.status("hfinfos", key) == "success":
        return "on_hf"
    dl = store.get("downloadinfos", key) or {}
    if paths.pdf(store.get("urlinfos", key)["record_date"], key, dl.get("format") or "pdf").exists():
        return "here"
    return "missing"


def run(paths: Paths, settings) -> tuple[list[str], str]:
    elections = load_elections(paths.config)
    store = InfoStore(paths).load()
    keys = store.keys()
    problems: list[str] = []
    decide: list[str] = []

    # -- the infos
    for key in keys:
        url = store.get("urlinfos", key)
        missing = [f for f in URL_FIELDS if f not in url]
        if missing:
            problems.append(f"{key}: urlinfo without {missing}")
        if not KEY_RE.match(key) or not key.startswith(paths.state + "."):
            problems.append(f"{key}: not <state>.<election>.<unit>.form20")
            continue
        election = elections.get(election_of(key))
        if election is None:
            problems.append(f"{key}: election {election_of(key)} not in state.yml")
        elif url.get("record_date") != election.counted_on:
            problems.append(f"{key}: record_date {url.get('record_date')}, its election counted on {election.counted_on}")
        if store.year.get(key) != election_of(key):
            problems.append(f"{key}: in {store.year.get(key)}'s files")
    for kind in STATUS_KINDS:
        orphans = [k for k in store.rows[kind] if k not in store.rows["urlinfos"]]
        if orphans:
            problems.append(f"{kind}: {len(orphans)} lines of no source (e.g. {orphans[0]})")
        bad = Counter(r.get("status") for r in store.rows[kind].values() if kind not in STATUSES.get(r.get("status"), ()))
        if bad:
            problems.append(f"{kind}: statuses not of §I3 for this kind {dict(bad)}")
        bad_sha = [r["record_key"] for r in store.rows[kind].values() if r.get("sha1") and not B32_SHA1_RE.match(r["sha1"])]
        if bad_sha:
            problems.append(f"{kind}: {len(bad_sha)} SHA-1s not in base32 (e.g. {bad_sha[0]})")
    lost = [k for k in keys if store.status("downloadinfos", k) == "success" and where_is_file(store, paths, k) == "missing"]
    if lost:
        problems.append(f"{len(lost)} sources downloaded, neither here nor on the dataset (e.g. {lost[0]}); `make import`")

    # -- the files here
    expected = set()
    for key in keys:
        dl = store.get("downloadinfos", key) or {}
        expected.add(paths.pdf(store.get("urlinfos", key)["record_date"], key, dl.get("format") or "pdf"))
    stray = [p for d in paths.all_pdfs() for p in d.glob("**/*") if p.is_file() and p.name != ".DS_Store"
             and p not in expected]
    if stray:
        problems.append(f"{len(stray)} files here of no source or not named <record_key>.<ext> (e.g. {stray[0]})")
    try:
        tracked = subprocess.run(["git", "ls-files", "import/pdfs"], cwd=paths.root, capture_output=True, text=True,
                                 timeout=60).stdout.split()
    except (OSError, subprocess.SubprocessError):
        tracked = []
    if tracked:
        problems.append(f"{len(tracked)} files of import/pdfs/ in git (e.g. {tracked[0]}): never (§I5)")

    # -- for a person
    rows = read_manifests(paths.manifests, elections)
    keyed, left = keyed_rows(rows, RecordKeys(paths.config, paths.state))
    for row, why in left:
        decide.append(f"{row.election} line {row.line} ({row['ac_no']} {row['ac_name']}): left out, {why}")
    for service, kind in SERVICES.items():
        limit = settings.attempts(service)
        past = [k for k in keys if store.status(kind, k) != "success" and store.row(kind, k).get("attempts", 0) >= limit]
        if past:
            decide.append(f"{service}: {len(past)} past the limit of {limit} tries: {', '.join(past[:10])}")
    gone = [k for k in keys if (store.get("downloadinfos", k) or {}).get("http_status") == 404
            and store.status("downloadinfos", k) != "success"]
    if gone:
        decide.append(f"the publisher answers 404 for {len(gone)} (to find elsewhere): {', '.join(gone[:12])}"
                      + (" …" if len(gone) > 12 else ""))
    bad_copies = [k for k in keys if (store.get("downloadinfos", k) or {}).get("from_folder")
                  and store.status("downloadinfos", k) != "success"]
    if bad_copies:
        decide.append(f"in a folder but not valid, to download again: {', '.join(bad_copies)}")

    covered: dict[str, set[int]] = defaultdict(set)
    for key, row in keyed.items():
        if store.status("downloadinfos", key) == "success" and not store.get("urlinfos", key).get("version_of"):
            covered[row.election].update(constituencies_of(row["ac_no"]))
    for code, election in elections.items():
        if not any(r.election == code for r in rows):
            continue
        want = set(range(1, election.constituencies + 1)) if election.house != "municipal" else set()
        lacking = sorted(want - covered[code])
        if lacking:
            decide.append(f"{code}: {len(lacking)} of {election.constituencies} constituencies with no valid Form 20: "
                          f"{', '.join(map(str, lacking[:40]))}" + (" …" if len(lacking) > 40 else ""))

    # -- the table, by election
    by_election: dict[str, Counter] = defaultdict(Counter)
    total: Counter = Counter()
    for key in keys:
        row = Counter(sources=1, **{where_is_file(store, paths, key): 1})
        row["downloaded"] = int(store.status("downloadinfos", key) == "success")
        row["on_archive"] = int(store.status("archiveinfos", key) == "success")
        row["on_wayback"] = int(store.status("waybackinfos", key) == "success")
        by_election[election_of(key)].update(row)
        total.update(row)
    lines = ["# Check", "", "`import_check` (import.md §I11) is not built yet: these are the repository's own checks.", ""]
    lines += ["## Problems", ""] + ([f"* {p}" for p in problems] or ["None."]) + [""]
    lines += ["## For a person to decide", ""] + ([f"* {d}" for d in decide] or ["Nothing."]) + [""]
    lines += ["## By election", "", "| | " + " | ".join(COLUMNS) + " |", "|---|" + "---:|" * len(COLUMNS)]
    for name in sorted(by_election):
        lines.append(f"| {name} | " + " | ".join(str(by_election[name][c]) for c in COLUMNS) + " |")
    lines.append("| **all** | " + " | ".join(f"**{total[c]}**" for c in COLUMNS) + " |")
    return problems, "\n".join(lines) + "\n"


__all__ = ["run", "KINDS"]
