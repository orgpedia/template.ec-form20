"""``hfinfo`` (a step of ``make pull_hf`` and ``make push_hf``): hfinfos from the state's index on the dataset
(import.md §I3; the template's spec §E3).

The index (``LFS/ec-form20/pdfs/<state>/<form>/<state>_<form>_index.tsv``, fetched by the makefile or written by ``ecform20 push``)
names every source the dataset has: its election's zip, its member ``<key>.<ext>``, size and SHA-1. It is the truth
(§I3): a source it names is on the dataset (``path``: the zip, ``member``, ``size``, ``sha1``); a source whose hfinfo
said ``success`` and that the index does not name is set back to ``not_attempted``. A SHA-1 that differs from
downloadinfo's is reported, never set right here.

``--prune``: a file here that is on the dataset with its SHA-1 is removed from ``import/pdfs/``.
"""

from __future__ import annotations

from collections import Counter

from docflow.util.dataset import read_index

from ecform20.imp.lib.hashes import sha1_b32_file
from ecform20.imp.lib.infos import InfoStore, now_utc
from ecform20.imp.lib.paths import Paths


def run(paths: Paths, prune: bool = False) -> Counter:
    from ecform20.state import KINDS
    indexes = [paths.lfs / k / paths.state / paths.form / f"{paths.state}_{paths.form}_index.tsv" for k in KINDS]
    if not any(i.exists() for i in indexes):
        raise SystemExit(f"no {indexes[0]}: run `make pull_hf` (or `make push_hf`) first")
    listed = {(m.zip, m.member): m for i in indexes if i.exists() for m in read_index(i)}
    store = InfoStore(paths).load(kinds=("urlinfos", "downloadinfos", "hfinfos"))
    counts: Counter = Counter(**{"files on the dataset": len(listed)})
    ts = now_utc()
    known = set()
    for key in store.keys():
        dl, hf = store.get("downloadinfos", key) or {}, store.row("hfinfos", key)
        ext = dl.get("format") or "pdf"
        where = (paths.zip_rel(key, ext=ext), f"{key}.{ext}")
        m = listed.get(where)
        if m is not None:
            known.add(where)
            fields = {"status": "success", "path": m.zip, "member": m.member, "size": m.size, "sha1": m.sha1,
                      "error": ""}
            if dl.get("sha1") and dl["sha1"] != m.sha1:
                fields["error"] = f"SHA-1 {m.sha1} on the dataset, {dl['sha1']} downloaded"
                counts["on the dataset with other bytes (check lists it)"] += 1
            if any(hf.get(k) != v for k, v in fields.items()):
                hf.update(fields, checked_at_utc=ts, updated_at_utc=ts)
                store.put("hfinfos", hf)
                counts["on the dataset: newly known"] += 1
            else:
                counts["on the dataset: as recorded"] += 1
            here = paths.pdf(None, key, ext)
            if prune and here.exists() and not fields["error"] and sha1_b32_file(here) == m.sha1:
                here.unlink()
                counts["removed from import/pdfs (on the dataset)"] += 1
        elif hf["status"] == "success":
            hf.update(status="not_attempted", path=None, member=None, size=None, sha1=None, checked_at_utc=ts,
                      updated_at_utc=ts, error="not in the dataset's index")
            store.put("hfinfos", hf)
            counts["marked on the dataset, not listed: set to not_attempted"] += 1
    stray = [f"{z}:{n}" for z, n in listed if (z, n) not in known]
    if stray:
        counts["files on the dataset of no source"] = len(stray)
        print("hfinfo: on the dataset, of no source: " + ", ".join(stray[:10]))
    counts["files written"] = store.save()
    return counts
