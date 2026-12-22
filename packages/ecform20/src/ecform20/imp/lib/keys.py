"""Record keys (import.md §I4; the template's spec §E4): ``<state>.<election>.<unit>.form20``.

The unit is ``ac<number>`` for an Assembly constituency, or an Assembly segment of a Lok Sabha election, the number
without padding as the publisher numbers it (``081`` → ``ac81``); a file for several constituencies takes the first
and last (``ac240-243``). The archive.org item is ``in.elections.`` and the key, so a key holds only what archive.org's
identifiers allow: letters, digits, ``.``, ``-``, ``_``.

A person's decisions are in import/config/record_keys.yml: a key given by hand to a file (a second file for one
constituency: ``mah.ae-2024.ac210-2.form20``), and the earlier versions a publisher replaced, each a source of its own.
"""

from __future__ import annotations

from pathlib import Path

import yaml

from ecform20.state import KEY_RE, constituencies_of, election_of, unit  # noqa: F401
from ecform20.state import make_key as _make_key


class RecordKeys:
    def __init__(self, config_dir: str | Path, state: str):
        self.state = state
        path = Path(config_dir) / "record_keys.yml"
        data = (yaml.safe_load(path.read_text(encoding="utf-8")) if path.exists() else None) or {}
        self.by_url: dict[str, str] = dict(data.get("by_url") or {})
        self.earlier_versions: dict[str, dict] = dict(data.get("earlier_versions") or {})
        seen: set[str] = set()
        for key in [*self.by_url.values(), *self.earlier_versions]:
            m = KEY_RE.match(key)
            if not m or m.group(1) != state:
                raise ValueError(f"record_keys.yml: {key} is not {state}.<election>.<unit>.form20")
            if key in seen:
                raise ValueError(f"record_keys.yml: {key} given twice")
            seen.add(key)
        for key, entry in self.earlier_versions.items():
            for need in ("version_of", "source_url"):
                if not entry.get(need):
                    raise ValueError(f"record_keys.yml: earlier version {key} has no {need}")

    def make_key(self, election: str, ac_no: str) -> str | None:
        return _make_key(self.state, election, ac_no)

    def key_for(self, election: str, ac_no: str, url: str) -> str | None:
        """The record_key of a manifest's row: given by hand for its URL, else made from its election and number."""
        return self.by_url.get(url) or self.make_key(election, ac_no)
