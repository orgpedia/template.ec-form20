"""``ecform20 take_pslists --from <folder> --election ae-2024`` (make take_pslists FROM=…): the lists of polling
stations a downloader saved (``download_ps``: ``<folder>/<District>/<ac_no>_<ac_name>.xlsx`` and its
``metadata.json``) laid out in the pslists domain (the template's spec §E3, §E5):

  import/xlsx/<state>/pslists/<election>/<state>.<election>.ac<n>.pslist.<lang>.xlsx    the list, as served
  import/config/pslists/manifests/<election>.csv      the constituencies, a row each, with the portal's codes
  import/infos/<state>/pslists/<election>/urlinfos.jsonl, downloadinfos.jsonl

The portal (the CEO's ``SearchInfo/ListPSs.aspx``) has no address a list: a list is the page's report for a district,
a constituency and a language, so its ``source_url`` is the page with them after ``#`` (``#district=25&ac=210&lang=en``).
The page gives no date: ``record_date`` is the election's counting day (the person's decision: these are its lists),
``downloaded_at_utc`` the file's time. A constituency the portal gave no list for (``no_data``, ``failed``) is
registered with its downloadinfo ``failed`` and the portal's message. Each file is checked (a zip with a sheet) and
kept once: one already here with the same bytes is passed over; one with other bytes is refused (a new version is a
person's decision).
"""

from __future__ import annotations

import csv
import io
import json
import shutil
import zipfile
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

from ecform20.imp.lib.hashes import sha1_b32_file
from ecform20.imp.lib.infos import InfoStore, now_utc
from ecform20.imp.lib.paths import Paths
from ecform20.state import load_state, make_key

PAGE = "https://ceoelection.maharashtra.gov.in/SearchInfo/ListPSs.aspx"
FIELDS = ("district", "district_value", "ac_no", "ac_name", "ac_value", "lang", "source_url", "local_file", "status",
          "note")


def is_xlsx(path: Path) -> bool:
  try:
    with zipfile.ZipFile(path) as z:
      return "xl/worksheets/sheet1.xml" in z.namelist()
  except zipfile.BadZipFile:
    return False


def stations(path: Path) -> int:
  """The rows of the list that are a station (`<no> - <name>`)."""
  import re
  with zipfile.ZipFile(path) as z:
    x = z.read("xl/worksheets/sheet1.xml").decode("utf-8")
  return len(re.findall(r"<row[^>]*>\s*<c [^>]*>(?:(?!</c>).)*?<t[^>]*>\s*\d+\s*[A-Za-z]?\s*-", x, flags=re.S))


def run(root: Path, folder: Path, election: str, lang: str = "en", page: str = PAGE) -> Counter:
  st = load_state(root)
  if election not in st.elections:
    raise SystemExit(f"take_pslists: {election} is not an election of state.yml")
  paths = Paths(st.root, st.code, st.dataset.split("/")[-1], "pslists")
  meta = json.loads((folder / "metadata.json").read_text(encoding="utf-8"))
  store = InfoStore(paths).load(kinds=("urlinfos", "downloadinfos"))
  counted_on, ts, c = st.elections[election].counted_on, now_utc(), Counter()
  rows = []
  for m in sorted(meta, key=lambda m: int(m["ac_no"])):
    key = make_key(st.code, election, m["ac_no"], "pslist")
    url = f"{page}#district={m['district_value']}&ac={m['ac_value']}&lang={lang}"
    src = folder / m["rel_path"]
    ok = m.get("status") == "ok" and src.is_file() and is_xlsx(src)
    rows.append({"district": m["district"], "district_value": m["district_value"], "ac_no": m["ac_no"],
                 "ac_name": m["ac_name"], "ac_value": m["ac_value"], "lang": lang, "source_url": url,
                 "local_file": m["rel_path"], "status": "ok" if ok else (m.get("status") or "failed"),
                 "note": "" if ok else (m.get("error") or "not a valid Excel file")})
    old = store.get("urlinfos", key)
    store.put("urlinfos", {**(old or {}), "record_key": key, "record_date": counted_on, "source_url": url,
                           "first_seen_utc": (old or {}).get("first_seen_utc") or ts, "last_seen_utc": ts,
                           "listed": True, "version_of": None, "election": election, "district": m["district"],
                           "ac_no": m["ac_no"], "ac_name": m["ac_name"], "source_page": page,
                           "portal_district": m["district_value"], "portal_ac": m["ac_value"]})
    dl = store.row("downloadinfos", key)
    if not ok:
      if dl.get("status") != "success":
        dl.update(status="failed", error=rows[-1]["note"], attempts=dl.get("attempts", 0) + 1, updated_at_utc=ts,
                  url_fetched=url, from_folder=f"{folder.parent.parent.name}/{folder.parent.name}/{folder.name}/"
                  f"{m['rel_path']}")
        store.put("downloadinfos", dl)
      c["no list from the portal"] += 1
      continue
    ext = f"{lang}.xlsx"
    dest = paths.pdf(counted_on, key, ext)
    sha1 = sha1_b32_file(src)
    if dest.exists():
      if sha1_b32_file(dest) != sha1:
        raise SystemExit(f"take_pslists: {dest} is here with other bytes than {src}: a new version is a person's "
                         "decision (record_keys.yml)")
      c["here already"] += 1
    else:
      dest.parent.mkdir(parents=True, exist_ok=True)
      shutil.copy2(src, dest)
      c["laid out"] += 1
    at = datetime.fromtimestamp(src.stat().st_mtime, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    dl.update(status="success", error="", attempts=max(dl.get("attempts", 0), 1), downloaded_at_utc=at,
              format=ext, sha1=sha1, size=src.stat().st_size, url_fetched=url, http_status=None,
              pdf_check="valid", from_folder=f"{folder.parent.parent.name}/{folder.parent.name}/{folder.name}/"
              f"{m['rel_path']}", stations=stations(src), next_attempt_after_utc=None, updated_at_utc=ts)
    store.put("downloadinfos", dl)
  out = paths.config / "manifests" / f"{election}.csv"
  out.parent.mkdir(parents=True, exist_ok=True)
  buf = io.StringIO()
  w = csv.DictWriter(buf, fieldnames=FIELDS, lineterminator="\n")
  w.writeheader()
  w.writerows(rows)
  out.write_text(buf.getvalue(), encoding="utf-8")
  c["constituencies"] = len(rows)
  c["infos files written"] = store.save()
  return c
