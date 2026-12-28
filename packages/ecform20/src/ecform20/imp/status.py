"""``make status``: the README's table, by election (import.md §I6).

Rewrites what is between ``<!-- status:start -->`` and ``<!-- status:end -->`` in README.md, and nothing else.
"""

from __future__ import annotations

import json
import re
from collections import Counter, defaultdict

from ecform20.imp.lib.elections import load_elections
from ecform20.imp.lib.infos import InfoStore
from ecform20.imp.lib.keys import election_of
from ecform20.imp.lib.paths import Paths

START, END = "<!-- status:start -->", "<!-- status:end -->"
COLUMNS = (("sources", "Sources"), ("downloaded", "Downloaded"), ("read", "Read"), ("waiting", "Waiting for OCR"), ("on_hf", "On the dataset"),
           ("on_archive", "archive.org"), ("on_wayback", "Wayback"))


def in_the_flow(root) -> dict[str, str]:
    """{record key: done, waiting or failed}, from the status records of the flow of Form 20s."""
    end = ".pdf.status.json"
    return {p.name[:-len(end)]: json.loads(p.read_text(encoding="utf-8")).get("status", "")
            for p in (root / "flow" / "form20").glob(f"*/output/*{end}")}


def table(store: InfoStore, elections, flow: dict[str, str] | None = None) -> str:
    flow = flow or {}
    rows: dict[str, Counter] = defaultdict(Counter)
    for key in store.keys():
        rows[election_of(key)].update(
            sources=1, downloaded=int(store.status("downloadinfos", key) == "success"),
            read=int(flow.get(key) == "done"), waiting=int(flow.get(key) == "waiting"),
            on_hf=int(store.status("hfinfos", key) == "success"),
            on_archive=int(store.status("archiveinfos", key) == "success"),
            on_wayback=int(store.status("waybackinfos", key) == "success"))
    order = sorted(rows, key=lambda c: (elections[c].counted_on if c in elections else "9999", c))
    lines = ["| Election | Counted on | " + " | ".join(label for _, label in COLUMNS) + " |",
             "|---|---|" + "---:|" * len(COLUMNS)]
    total: Counter = Counter()
    for code in order:
        total.update(rows[code])
        name = elections[code].topic if code in elections else code
        when = elections[code].counted_on if code in elections else ""
        lines.append(f"| {name} | {when} | " + " | ".join(str(rows[code][c]) for c, _ in COLUMNS) + " |")
    lines.append("| **all** | | " + " | ".join(f"**{total[c]}**" for c, _ in COLUMNS) + " |")
    lines += ["", "_Written by `make status`._"]
    return "\n".join(lines)


def run(paths: Paths) -> Counter:
    store = InfoStore(paths).load()
    readme = paths.root / "README.md"
    text = readme.read_text(encoding="utf-8")
    if START not in text or END not in text:
        raise SystemExit(f"README.md has no {START} … {END}")
    new = re.sub(re.escape(START) + r".*?" + re.escape(END),
                 lambda _: f"{START}\n{table(store, load_elections(paths.config), in_the_flow(paths.root))}\n{END}", text, flags=re.S)
    readme.write_text(new, encoding="utf-8")
    return Counter(sources=len(store.keys()))
