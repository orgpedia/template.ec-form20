"""``make push_wayback``: the Wayback Machine's copy of each source's URL (Save Page Now 2; import.md §I6, §I7a).

From the reference repository's Save Page Now code, its names and settings brought to import.md 1.1 (the
``wayback:`` block of settings.yml). The last of the copies here (SPEC.md §F4.5): after the dataset and archive.org.
A source with no URL (a file given by hand) is not sent.

A source is sent when it was downloaded, has no capture yet, has no capture job open, has had fewer tries than
``wayback_attempts``, and was not tried today. Oldest first. ``--force``: a source tried
today is sent again now (the limit of tries still holds).

Jobs, not waits. A capture is submitted (``POST /save``) and its ``job_id`` written to waybackinfos at once
(``status: pending``); the run then keeps at most ``wayback.in_flight`` jobs open, asking ``/save/status/<job_id>``
until each is done. A job still open when the run ends (budget spent, Ctrl-C, the poll timeout) stays ``pending``
and the next run tracks it again, so a capture is never submitted twice.

``--check``: before submitting, ask the Wayback Machine's index (CDX) whether the URL was captured already with
these bytes (the CDX digest is the SHA-1 in base32); if so it is recorded and not submitted. Worth it on a backlog,
not on the daily run, where the sources are new. Needs IA_ACCESS_KEY and IA_SECRET_KEY (.env).

SPN2: https://docs.google.com/document/d/1Nsv52MvSjbLb2PCpHlat0gkzw0EvtSgpKHu4mk0MnrA
"""

from __future__ import annotations

import os
import time
from collections import Counter

import requests
from dotenv import load_dotenv

from ecform20.imp.lib.dates import next_day_utc
from ecform20.imp.lib.infos import InfoStore, now_utc
from ecform20.imp.lib.keys import election_of
from ecform20.imp.lib.paths import Paths
from ecform20.imp.lib.runlog import Budget, RunLog

SAVE_URL = "https://web.archive.org/save"
STATUS_URL = "https://web.archive.org/save/status/{job_id}"
CDX_URL = "https://web.archive.org/cdx/search/cdx"
ACCOUNT_DAILY = "error:too-many-daily-captures"   # the account's day is used up: stop submitting
URL_DAILY = "already captured"                    # ...unless the message is about this one URL
SESSION_LIMIT = "error:user-session-limit"        # too many jobs open: wait for some to finish
POLL_SECONDS = 10
SUBMIT_GAP_SECONDS = 5
BACKOFF_SECONDS = (60, 120, 300)                  # after a 429, before the next submit
CHECK_GAP_SECONDS = 1


class ServiceError(Exception):
    def __init__(self, message: str, status: int | None = None):
        super().__init__(message)
        self.status = status


def _call(session: requests.Session, method: str, url: str, **kwargs) -> dict:
    try:
        r = session.request(method, url, timeout=120, **kwargs)
    except requests.RequestException as exc:
        raise ServiceError(f"request failed: {exc}") from exc
    if r.status_code == 429 or r.status_code >= 500:
        raise ServiceError(f"HTTP {r.status_code}: {r.text[:200]}", r.status_code)
    try:
        return r.json()
    except ValueError as exc:
        raise ServiceError(f"HTTP {r.status_code} non-JSON response: {r.text[:200]}", r.status_code) from exc


def submit(session: requests.Session, url: str, settings) -> dict:
    """POST /save: ``{"job_id": ...}``, or ``{"status": "error", "status_ext": ..., "message": ...}``."""
    data = {"url": url, "capture_all": "1", "skip_first_archive": "1",
            "if_not_archived_within": f"{settings.wb('reuse_days', 30)}d"}
    return _call(session, "POST", SAVE_URL, data=data)


def job_status(session: requests.Session, job_id: str) -> dict:
    return _call(session, "GET", STATUS_URL.format(job_id=job_id))


def find_capture(session: requests.Session, url: str, sha1: str, since: str = "") -> str:
    """The latest capture of ``url`` with these bytes (CDX digest = SHA-1 base32), newer than ``since``
    (YYYYMMDD) if given: its timestamp, or ""."""
    params = {"url": url, "output": "json", "fl": "timestamp,digest", "filter": "statuscode:200"}
    if since:
        params["from"] = since
    r = session.get(CDX_URL, params=params, timeout=120)
    if r.status_code == 429 or r.status_code >= 500:
        raise ServiceError(f"CDX HTTP {r.status_code}", r.status_code)
    try:
        rows = r.json()[1:] if r.text.strip() else []
    except ValueError:
        return ""
    stamps = [t for t, digest in rows if not sha1 or digest == sha1]
    return max(stamps) if stamps else ""


def select(store: InfoStore, limit: int, only: str | None = None, now: str | None = None,
           force: bool = False) -> list[str]:
    now, chosen = now or now_utc(), []
    for key in store.keys():
        url = store.get("urlinfos", key)
        if (only and election_of(key) != only) or not url.get("source_url"):
            continue
        if store.status("downloadinfos", key) != "success" or store.status("waybackinfos", key) in ("success", "pending"):
            continue
        wb = store.row("waybackinfos", key)
        if wb.get("attempts", 0) >= limit or (not force and (wb.get("next_attempt_after_utc") or "") > now):
            continue
        chosen.append(key)
    chosen.sort(key=lambda k: (store.get("urlinfos", k).get("record_date") or "9999", k))
    return chosen


def open_jobs(store: InfoStore, only: str | None = None) -> list[str]:
    return sorted(k for k, wb in store.rows["waybackinfos"].items()
                  if wb.get("status") == "pending" and wb.get("job_id") and not (only and election_of(k) != only))


def _captured(wb: dict, url: str, stamp: str, ts: str, found_by: str) -> None:
    wb.update(status="success", error="", timestamp=stamp, url=url, found_by=found_by, updated_at_utc=ts,
              next_attempt_after_utc=None, archive_url=f"https://web.archive.org/web/{stamp}/{url}",
              content_url=f"https://web.archive.org/web/{stamp}id_/{url}")


def _failed(wb: dict, reason: str, message: str, ts: str) -> None:
    wb.update(status="failed", error=f"{reason}: {message}".strip(": ")[:300], updated_at_utc=ts,
              next_attempt_after_utc=next_day_utc())


def run(paths: Paths, settings, only: str | None = None, max_records: int = 0, budget_seconds: float = 0,
        max_attempts: int = 0, dry_run: bool = False, check: bool = False, force: bool = False,
        sleep=time.sleep) -> Counter:
    store = InfoStore(paths).load(kinds=("urlinfos", "downloadinfos", "waybackinfos"))
    limit = settings.attempts("wayback", max_attempts)
    queue = select(store, limit, only, force=force)
    if max_records:
        queue = queue[:max_records]
    jobs = open_jobs(store, only)
    counts: Counter = Counter(selected=len(queue))
    if jobs:
        counts["open jobs from before"] = len(jobs)
    print(f"push_wayback: {len(queue)} sources to submit{' (index checked first)' if check else ''}, "
          f"{len(jobs)} jobs open from before; at most {settings.wb('in_flight', 4)} at once", flush=True)
    if dry_run or not (queue or jobs):
        return counts
    load_dotenv(paths.root / ".env")
    access, secret = os.environ.get("IA_ACCESS_KEY", ""), os.environ.get("IA_SECRET_KEY", "")
    if not access or not secret:
        raise SystemExit("IA_ACCESS_KEY and IA_SECRET_KEY are needed (.env)")
    session = requests.Session()
    session.headers.update({"Accept": "application/json", "Authorization": f"LOW {access}:{secret}"})
    budget, log = Budget(budget_seconds), RunLog(paths.logs, "push_wayback")
    sha1 = lambda key: store.get("downloadinfos", key).get("sha1") or ""  # noqa: E731
    source = lambda key: store.get("urlinfos", key)["source_url"]  # noqa: E731

    def record(key: str, wb: dict, note: str) -> None:
        store.put("waybackinfos", wb)
        store.save()
        log.event("try", record_key=key, status=wb["status"], error=wb.get("error"), job_id=wb.get("job_id"))
        print(f"{key}: {note}", flush=True)

    # 1. --check: what the index has already is recorded, not submitted
    if check:
        left = []
        for key in queue:
            if budget.spent():
                left.append(key)
                continue
            try:
                stamp = find_capture(session, source(key), sha1(key))
            except (ServiceError, requests.RequestException):
                stamp = ""
            if stamp:
                wb = store.row("waybackinfos", key)
                _captured(wb, source(key), stamp, now_utc(), "cdx")
                record(key, wb, f"in the index already {stamp}")
                counts["in the index already"] += 1
            else:
                left.append(key)
            sleep(CHECK_GAP_SECONDS)
        queue = left

    # 2. submit, keeping at most wayback_in_flight jobs open; track every open job until it is done
    started = {k: time.time() for k in jobs}
    backoff, stop_submitting, failures_in_a_row = 0, False, 0
    next_submit = 0.0
    while queue or started:
        if budget.spent() and queue:
            counts["left for the next run (budget spent)"] = len(queue)
            queue = []
        # submit
        while queue and not stop_submitting and len(started) < settings.wb('in_flight', 4) and time.time() >= next_submit:
            key = queue.pop(0)
            wb, url, ts = store.row("waybackinfos", key), source(key), now_utc()
            try:
                body = submit(session, url, settings)
            except ServiceError as exc:
                if exc.status == 429:  # too many requests: the same source again after a wait
                    queue.insert(0, key)
                    next_submit = time.time() + BACKOFF_SECONDS[min(backoff, len(BACKOFF_SECONDS) - 1)]
                    backoff += 1
                    counts["waits (429)"] += 1
                    break
                failures_in_a_row += 1
                wb.update(attempts=wb.get("attempts", 0) + 1, url=url, job_id=None)
                _failed(wb, "service_failure", str(exc), ts)
                record(key, wb, f"failed {wb['error']}")
                counts["failed"] += 1
                if failures_in_a_row >= settings.circuit_breaker:
                    counts["stopped: the service failed in a row"] += 1
                    stop_submitting = True
                continue
            backoff, failures_in_a_row = 0, 0
            if body.get("job_id"):
                wb.update(attempts=wb.get("attempts", 0) + 1, url=url, job_id=body["job_id"], status="pending",
                          error="", submitted_at_utc=ts, updated_at_utc=ts, next_attempt_after_utc=None)
                record(key, wb, f"submitted {body['job_id']}")
                started[key] = time.time()
                counts["submitted"] += 1
                next_submit = time.time() + SUBMIT_GAP_SECONDS
                continue
            ext, message = body.get("status_ext", "error"), body.get("message", "")
            if ext == SESSION_LIMIT:  # too many open: wait for ours to finish
                queue.insert(0, key)
                next_submit = time.time() + (POLL_SECONDS if started else BACKOFF_SECONDS[0])
                break
            if ext == ACCOUNT_DAILY and URL_DAILY in message:  # this URL was captured today: find that capture
                stamp = ""
                try:
                    stamp = find_capture(session, url, sha1(key), since=time.strftime("%Y%m%d", time.gmtime()))
                except (ServiceError, requests.RequestException):
                    pass
                if stamp:
                    _captured(wb, url, stamp, ts, "cdx")
                    record(key, wb, f"captured today already {stamp}")
                    counts["captured today already"] += 1
                    continue
            wb.update(attempts=wb.get("attempts", 0) + 1, url=url, job_id=None)
            _failed(wb, ext, message, ts)
            record(key, wb, f"failed {wb['error']}")
            counts["failed"] += 1
            if ext == ACCOUNT_DAILY and URL_DAILY not in message:
                counts["stopped submitting: Save Page Now's daily limit"] += 1
                stop_submitting = True
        if stop_submitting:
            queue = []
        if not started:
            if queue:
                sleep(max(0.0, next_submit - time.time()))
            continue
        sleep(POLL_SECONDS)
        # track
        for key in list(started):
            wb, ts = store.row("waybackinfos", key), now_utc()
            try:
                st = job_status(session, wb["job_id"])
            except ServiceError:
                st = {"status": "pending"}  # asked again next round
            if st.get("status") == "success" and st.get("timestamp"):
                _captured(wb, wb.get("url") or source(key), st["timestamp"], ts, "spn")
                record(key, wb, f"captured {wb['archive_url']}")
                counts["captured"] += 1
                del started[key]
            elif st.get("status") == "error":
                _failed(wb, st.get("status_ext", "error"), st.get("message", ""), ts)
                record(key, wb, f"failed {wb['error']}")
                counts["failed"] += 1
                del started[key]
            elif time.time() - started[key] > settings.wb('max_wait_minutes', 10) * 60:
                counts["still open (tracked next run)"] += 1
                del started[key]  # stays pending, with its job_id
        if budget.spent() and not queue and started:
            counts["still open (tracked next run)"] += len(started)
            break
    counts["files written"] = store.save()
    log.close(counts)
    return counts
