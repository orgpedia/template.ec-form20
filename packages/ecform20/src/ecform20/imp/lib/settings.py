"""import/config/settings.yml in the shape of import.md §I7d: the repository's shape at the top, then the tries, the
pauses, the windows, and a block each for the publisher, the crawl, the Wayback Machine, archive.org and pdfinfo.

A name at the top that §I7d does not have is refused (§I11): what only this repository needs goes inside a block.
"""

from __future__ import annotations

from dataclasses import dataclass, field, fields
from pathlib import Path

import yaml

SERVICES = ("download", "wayback", "archive")
LAYOUTS = ("files", "zips")


@dataclass(frozen=True)
class Settings:
    domains: str | None = None            # the state: its code is the domain (the template's spec §E1)
    layout: str = "zips"                  # a zip an election on the dataset (§E3)
    dataset: str = ""
    publisher: dict = field(default_factory=dict)
    download_attempts: int = 10
    wayback_attempts: int = 5
    archive_attempts: int = 3
    pause_seconds: tuple[float, float] = (1.0, 4.0)
    second_go_pause_seconds: float = 30
    circuit_breaker: int = 10
    timeout_seconds: float = 60
    crawl: dict = field(default_factory=dict)
    daily_days: int = 7
    weekly_days: int = 21
    wayback: dict = field(default_factory=dict)
    archive: dict = field(default_factory=dict)
    artifact_retention_days: int = 14
    pdfinfo: dict = field(default_factory=dict)

    @property
    def with_domains(self) -> bool:
        return self.domains is not None

    def attempts(self, service: str, override: int = 0) -> int:
        """The limit of tries for a service: MAX_ATTEMPTS for this run if given, else the file's."""
        if service not in SERVICES:
            raise ValueError(f"no limit of tries for {service!r}")
        return override or getattr(self, f"{service}_attempts")

    # -- the blocks, with import.md's defaults
    def wb(self, name: str, default):
        return self.wayback.get(name, default)

    def ar(self, name: str, default):
        return self.archive.get(name, default)

    @property
    def archive_enabled(self) -> bool:
        return bool(self.archive.get("enabled", False))

    @property
    def clients(self) -> dict[str, str]:
        """Host → client (`chrome` or `requests`); a host not named: `requests`."""
        return dict(self.publisher.get("clients") or {})

    @property
    def user_agent(self) -> str:
        return self.publisher.get("user_agent") or "Mozilla/5.0 (ec-form20; Orgpedia)"


def load_settings(config_dir: str | Path) -> Settings:
    path = Path(config_dir) / "settings.yml"
    raw = yaml.safe_load(path.read_text(encoding="utf-8")) if path.exists() else {}
    values = dict(raw or {})
    unknown = set(values) - {f.name for f in fields(Settings)}
    if unknown:
        raise ValueError(f"{path}: unknown settings at the top {sorted(unknown)}: a block's name, or a name inside one")
    if values.get("domains") in (None, "none", False):
        values["domains"] = None
    if values.get("layout", "files") not in LAYOUTS:
        raise ValueError(f"{path}: layout must be one of {LAYOUTS}")
    for name in ("pause_seconds",):
        if name in values:
            low, high = values[name]
            if low < 1 or high < low:
                raise ValueError(f"{path}: {name} must be [low, high] with 1 <= low <= high")
            values[name] = (float(low), float(high))
    for block in ("publisher", "crawl", "wayback", "archive", "pdfinfo"):
        if values.get(block) is None:
            values.pop(block, None)
    return Settings(**values)
