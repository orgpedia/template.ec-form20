"""Times: UTC to the second everywhere (import.md §I4a); the old logs of maheci, written in India's time, made UTC."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

IST = timezone(timedelta(hours=5, minutes=30))


def ist_to_utc(text: str | None) -> str | None:
    """'2026-12-07 17:34:32' in India's time (maheci's download_log.csv) → '2026-12-07T12:04:32Z'."""
    if not text:
        return None
    local = datetime.strptime(text[:19], "%Y-%m-%d %H:%M:%S").replace(tzinfo=IST)
    return local.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def next_day_utc(now: datetime | None = None) -> str:
    """The start of tomorrow in India, in UTC: a source tried today waits for it (§I7 rule 3)."""
    now = (now or datetime.now(timezone.utc)).astimezone(IST)
    tomorrow = (now + timedelta(days=1)).replace(hour=0, minute=0, second=0, microsecond=0)
    return tomorrow.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def days_ago_utc(days: int) -> str:
    return (datetime.now(timezone.utc) - timedelta(days=days)).strftime("%Y-%m-%dT%H:%M:%SZ")


def file_date(path) -> str:
    """A file's modification day, as a date (§I4a: a day, never a made-up time)."""
    return datetime.fromtimestamp(path.stat().st_mtime, IST).strftime("%Y-%m-%d")
