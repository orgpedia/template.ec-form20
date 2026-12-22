"""What each run did: import/logs/<run_id>.jsonl, a line an event (import.md §I2); and ``--budget`` (§I7 rule 6)."""

from __future__ import annotations

import json
import time
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path


def new_run_id(program: str) -> str:
    return f"{datetime.now(timezone.utc):%Y-%m-%dT%H%M%S}-{program}"


class RunLog:
    def __init__(self, logs_dir: Path, program: str, run_id: str | None = None):
        self.run_id = run_id or new_run_id(program)
        self.program = program
        self.path = Path(logs_dir) / f"{self.run_id}.jsonl"
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.event("start")

    def event(self, event: str, **fields) -> None:
        line = {"time_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), "program": self.program,
                "event": event, **fields}
        with self.path.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(line, ensure_ascii=False, sort_keys=True) + "\n")

    def close(self, counts: Counter) -> None:
        self.event("end", counts=dict(counts))


class Budget:
    """``--budget`` seconds: no new work is started after them (§I7 rule 6). 0: no limit."""

    def __init__(self, seconds: float = 0):
        self.deadline = time.monotonic() + seconds if seconds else None

    def spent(self) -> bool:
        return self.deadline is not None and time.monotonic() > self.deadline
