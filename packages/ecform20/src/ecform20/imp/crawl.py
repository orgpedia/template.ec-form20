"""``make crawl``: the listing pages the manifests name, kept as evidence; then ``register`` (import.md §I6, SPEC.md §F4.5).

The manifests are the list of sources (a person's, SPEC.md §F4.2); the pages they name in ``source_page`` (the CEO's
Form 20 pages, the districts' election pages) are fetched once a run, each as it is served, into
``import/crawl/<run_id>/pages/`` with ``pages.jsonl`` (its URL, status, size, the UTC time of the fetch to the second,
§I4a) and ``crawl.json``. A page that fails is recorded and the run goes on: the pages are evidence, not the list.
``PAGES=0`` (``--no-pages``) registers without fetching, where the network is not reachable.

``make push_hf`` packs the runs of a month into ``crawl/<state>/<form>/<YYYY-MM>.zip`` on the dataset (§I5).
"""

from __future__ import annotations

import json
from collections import Counter

from ecform20.imp import register
from ecform20.imp.lib.http import Fetcher
from ecform20.imp.lib.infos import now_utc
from ecform20.imp.lib.elections import load_elections
from ecform20.imp.lib.manifests import read_manifests
from ecform20.imp.lib.paths import Paths
from ecform20.imp.lib.runlog import new_run_id


def listing_pages(paths: Paths, only: str | None = None) -> list[str]:
    rows = read_manifests(paths.manifests, load_elections(paths.config))
    return sorted({r["source_page"] for r in rows if r["source_page"] and (not only or r.election == only)})


def run(paths: Paths, settings, fetch_pages: bool = True, only: str | None = None, max_attempts: int = 0) -> Counter:
    run_id = new_run_id("crawl")
    run_dir = paths.crawl / run_id
    pages = listing_pages(paths, only)
    started = now_utc()
    counts: Counter = Counter(**{"listing pages": len(pages)})
    seen_at: dict[str, str] = {}
    if fetch_pages and pages:
        (run_dir / "pages").mkdir(parents=True, exist_ok=True)
        fetcher = Fetcher(settings)
        try:
            with (run_dir / "pages.jsonl").open("w", encoding="utf-8") as out:
                for n, url in enumerate(pages, 1):
                    status, body, error, answered = fetcher.fetch(url)
                    fetched = now_utc()
                    line = {"url": url, "status": status, "fetched_at_utc": fetched, "error": error,
                            "answered_url": answered, "size": len(body) if body is not None else None, "file": None}
                    if status == 200 and body is not None:
                        name = f"pages/{n:03d}.html"
                        (run_dir / name).write_bytes(body)
                        line["file"] = name
                        seen_at[url] = fetched
                        counts["pages fetched"] += 1
                    else:
                        counts["pages failed"] += 1
                    out.write(json.dumps(line, ensure_ascii=False, sort_keys=True) + "\n")
                    print(f"[{n}/{len(pages)}] {url}: {status or ''} {error}".rstrip(), flush=True)
        finally:
            fetcher.close()
    elif not fetch_pages:
        counts["pages not fetched (PAGES=0)"] = len(pages)
    run_dir.mkdir(parents=True, exist_ok=True)
    (run_dir / "crawl.json").write_text(json.dumps(
        {"run_id": run_id, "started_utc": started, "ended_utc": now_utc(), "pages": len(pages),
         "fetched": counts["pages fetched"], "election": only}, indent=1) + "\n", encoding="utf-8")
    counts.update({f"register: {k}": v for k, v in
                   register.run(paths, settings, seen_at, started, max_attempts, only).items()})
    return counts
