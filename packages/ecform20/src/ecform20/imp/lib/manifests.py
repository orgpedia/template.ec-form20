"""import/config/manifests/<election>.csv: the lists of sources a person keeps (SPEC.md §F4.2).

A row a file the publisher lists, in the publisher's words: ``district, ac_no, ac_name, pc_no, pc_name, url,
source_page, note``; then ``local_file`` (where a copy is, under the folder ``download FROM=`` is given),
``first_seen`` (the day it was first seen, for rows brought from an older repository: a date, §I4a) and ``skip``
(a reason: a row kept for the record, never registered).
"""

from __future__ import annotations

import csv
from dataclasses import dataclass
from pathlib import Path

from ecform20.imp.lib.keys import RecordKeys

COLUMNS = ("district", "ac_no", "ac_name", "pc_no", "pc_name", "url", "source_page", "note", "local_file",
           "first_seen", "skip")
PUBLISHER_FIELDS = ("district", "ac_no", "ac_name", "pc_no", "pc_name", "source_page", "note")


@dataclass(frozen=True)
class Row:
    election: str
    line: int
    fields: dict

    def __getitem__(self, name: str) -> str:
        return self.fields.get(name) or ""


def read_manifest(path: Path) -> list[Row]:
    election = path.stem
    with path.open(newline="", encoding="utf-8") as handle:
        reader = csv.DictReader(handle)
        missing = [c for c in COLUMNS if c not in (reader.fieldnames or [])]
        if missing:
            raise ValueError(f"{path}: columns missing {missing}")
        extra = [c for c in reader.fieldnames or [] if c not in COLUMNS]
        if extra:
            raise ValueError(f"{path}: unknown columns {extra}")
        return [Row(election, n, {k: (v or "").strip() for k, v in r.items()}) for n, r in enumerate(reader, 2)]


def read_manifests(manifests_dir: Path, elections: dict | None = None) -> list[Row]:
    rows: list[Row] = []
    for path in sorted(Path(manifests_dir).glob("*.csv")):
        if elections is not None and path.stem not in elections:
            raise ValueError(f"{path}: {path.stem} is not an election of state.yml")
        rows.extend(read_manifest(path))
    return rows


def write_manifest(path: Path, rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    part = path.with_name(path.name + ".part")
    with part.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(COLUMNS), lineterminator="\n")
        writer.writeheader()
        for row in rows:
            writer.writerow({c: row.get(c, "") for c in COLUMNS})
    part.replace(path)


def keyed_rows(rows: list[Row], record_keys: RecordKeys) -> tuple[dict[str, Row], list[tuple[Row, str]]]:
    """The rows to register, by record_key; and the rows left out, each with why (skip, no key, a key twice)."""
    keyed: dict[str, Row] = {}
    left: list[tuple[Row, str]] = []
    for row in rows:
        if row["skip"]:
            left.append((row, f"skip: {row['skip']}"))
            continue
        key = record_keys.key_for(row.election, row["ac_no"], row["url"])
        if not key:
            left.append((row, f"no key from ac_no {row['ac_no']!r}"))
        elif not row["url"] and not row["local_file"]:
            left.append((row, "neither a url nor a local_file"))
        elif key in keyed:
            left.append((row, f"{key} twice (line {keyed[key].line}): a key in record_keys.yml settles it"))
        else:
            keyed[key] = row
    return keyed, left
