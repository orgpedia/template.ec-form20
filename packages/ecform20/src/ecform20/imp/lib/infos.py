"""The six kinds of info (import.md §I3), kept as the dataset keeps them.

A file a kind and election: ``import/infos/<state>/<election>/<kind>.jsonl``, beside the sources
(``import/pdfs/<state>/<election>/``), one line a source, joined by ``record_key``, sorted by it, the election that of
the source's key. **One writer a kind:** each kind is written by one
program only, and a source has a line in a kind once that kind's program has done something with it; no line means
``not_attempted`` (``row()`` hands back a fresh one, written only if the program ``put``s it). Written a file at a
time, atomically, and only the files that changed, so a run that changes nothing changes nothing in git. A file
written that was not read first, or that another program changed since it was read, is read again and its other
lines kept.
"""

from __future__ import annotations

import json
import os
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterable, Iterator

from ecform20.imp.lib.paths import Paths
from ecform20.state import election_of

KINDS = ("urlinfos", "downloadinfos", "pdfinfos", "hfinfos", "waybackinfos", "archiveinfos")
STATUS_KINDS = tuple(kind for kind in KINDS if kind != "urlinfos")
SERVICE_KINDS = ("downloadinfos", "hfinfos", "waybackinfos", "archiveinfos")   # pdfinfos only reads a file
URL_FIELDS = ("record_key", "record_date", "source_url", "first_seen_utc", "last_seen_utc", "listed", "version_of")

# §I3's statuses, and the kinds each may be used in; a repository adds none
STATUSES = {
    "not_attempted": KINDS,
    "pending": ("waybackinfos",),
    "success": KINDS,
    "failed": KINDS,
    "packed": ("hfinfos",),
    "to_remove": ("hfinfos",),
    "skipped": ("archiveinfos",),
    "rejected": ("archiveinfos",),
}


def now_utc() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def new_status_row(kind: str, record_key: str) -> dict:
    """The fields every kind but urlinfos has (§I3); a service's kinds also count tries."""
    row = {"record_key": record_key, "status": "not_attempted", "error": "", "updated_at_utc": None}
    if kind in SERVICE_KINDS:
        row.update(attempts=0, next_attempt_after_utc=None)
    return row


class InfoError(Exception):
    pass


class InfoStore:
    """The infos, read by kind and election, written back atomically. (`year` is each source's partition, its
    election: the name kept from import.md's year files.)"""

    def __init__(self, paths: Paths):
        self.paths = paths
        self.rows: dict[str, dict[str, dict]] = {kind: {} for kind in KINDS}
        self.year: dict[str, str] = {}               # record_key → its partition, the election in its key
        self._read: dict[Path, float] = {}            # file → modification time when read
        self._dirty: set[tuple[str, str]] = set()     # (kind, election)

    def files(self, kinds: Iterable[str] = KINDS) -> Iterator[tuple[str, str, Path]]:
        for kind in kinds:
            for path in sorted(self.paths.infos.glob(self.paths.infos_glob(kind))):
                yield kind, path.parent.name, path

    # -- reading
    def load(self, kinds: Iterable[str] = KINDS) -> "InfoStore":
        kinds = tuple(kinds)
        if "urlinfos" not in kinds:
            kinds = ("urlinfos", *kinds)       # every source is registered by its urlinfo
        for kind, year, path in self.files(kinds):
            self._read[path] = path.stat().st_mtime
            for line_no, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
                if not line.strip():
                    continue
                row = json.loads(line)
                key = row.get("record_key")
                if not key:
                    raise InfoError(f"{path}:{line_no}: no record_key")
                if key in self.rows[kind]:
                    raise InfoError(f"{path}:{line_no}: {key} twice in {kind}")
                if election_of(key) != year:
                    raise InfoError(f"{path}:{line_no}: {key} in {year}'s file")
                self.rows[kind][key] = row
                if kind == "urlinfos":
                    self.year[key] = year
                elif self.year.get(key) not in (None, year):
                    raise InfoError(f"{path}:{line_no}: {key} in {year}, its urlinfo in {self.year[key]}")
        return self

    def get(self, kind: str, key: str) -> dict | None:
        return self.rows[kind].get(key)

    def row(self, kind: str, key: str) -> dict:
        """A source's line in a kind, or a fresh not_attempted one (not written unless put)."""
        found = self.rows[kind].get(key)
        return dict(found) if found is not None else new_status_row(kind, key)

    def status(self, kind: str, key: str) -> str:
        found = self.rows[kind].get(key)
        return found.get("status", "not_attempted") if found else "not_attempted"

    def keys(self) -> list[str]:
        return sorted(self.rows["urlinfos"])

    # -- writing
    def put(self, kind: str, row: dict) -> None:
        key = row["record_key"]
        if kind == "urlinfos":
            old = self.rows["urlinfos"].get(key)
            if old is not None and old.get("record_date") != row.get("record_date"):
                raise InfoError(f"{key}: record_date is set once (§I4); it is {old.get('record_date')}, "
                                f"not {row.get('record_date')}")
            self.year[key] = election_of(key)
        elif key not in self.year:
            raise InfoError(f"{key}: not registered (no urlinfo)")
        row = dict(row)
        if kind != "urlinfos":
            row.setdefault("updated_at_utc", now_utc())
            if not row.get("updated_at_utc"):
                row["updated_at_utc"] = now_utc()
        self.rows[kind][key] = row
        self._dirty.add((kind, self.year[key]))

    def save(self) -> int:
        """Write every file whose lines changed; returns how many files were written."""
        written = 0
        for kind, year in sorted(self._dirty):
            path = self.paths.infos_file(kind, year)
            rows = {k: r for k, r in self.rows[kind].items() if self.year.get(k) == year}
            if path.exists() and (path not in self._read or path.stat().st_mtime != self._read[path]):
                for line in path.read_text(encoding="utf-8").splitlines():   # another program's lines are kept
                    if line.strip():
                        old = json.loads(line)
                        rows.setdefault(old["record_key"], old)
            text = "".join(json.dumps(rows[k], ensure_ascii=False, sort_keys=True) + "\n" for k in sorted(rows))
            if not (path.exists() and path.read_text(encoding="utf-8") == text):
                _write_atomic(path, text)
                written += 1
            self._read[path] = path.stat().st_mtime
        self._dirty.clear()
        return written


def _write_atomic(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=f".{path.name}.", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(text)
        os.replace(tmp, path)
    except BaseException:
        if os.path.exists(tmp):
            os.unlink(tmp)
        raise
