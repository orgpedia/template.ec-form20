"""The first of the two steps for new data (the template's spec §E16a): the files behind a link, fetched once into the
state's repository, with a list of them. ``make add`` (ecform20/add.py) does the rest.

  import/fetch/<name>/fetch.py       the program for this link: each election office's site is built its own way
  import/fetch/<name>/manifest.csv   a line a file: where it came from and what it is of (COLUMNS)
  import/fetch/<name>/files/         the files (not in git; make add puts them in import/, and the dataset has them)

A fetch.py finds the links and says which election and constituency each is of; the rest is here:

    from ecform20.imp.fetching import Fetch
    f = Fetch(__file__)
    page = "https://ceo.example.gov.in/form20-2026"
    for url, text in f.links(page, r"\\.pdf$"):
        n = text.split("-")[0]                                    # "12-Name" → constituency 12
        f.get(url, election="ae-2026", ac_no=n, ac_name=text, source_page=page)
    f.done()

Run it from the repository (``make fetch NAME=<name>``) as often as needed: a file here is not fetched again. Files that
came another way (by hand, by mail) need no program: put them in files/ and write their lines in manifest.csv.
"""

from __future__ import annotations

import csv
import re
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import unquote, urljoin, urlparse

# election: ge-2024, ae-2026, ab-2025, gb-2025; for a list of polling stations its own: ae-2026, rev-2026-10-29
# form: form20 (when empty) or pslist (a list of polling stations). path: below the manifest's folder.
# counted_on: the counting day, YYYY-MM-DD, when known. error: why there is no file; the line is kept.
COLUMNS = ("election", "form", "ac_no", "ac_name", "pc_no", "pc_name", "url", "source_page", "link_text", "counted_on",
           "path", "error")


def read(path: Path) -> list[dict]:
  """The manifest's lines, each checked for its columns."""
  with path.open(newline="", encoding="utf-8-sig") as fh:
    r = csv.DictReader(fh)
    lacking = [c for c in ("election", "path") if c not in (r.fieldnames or [])]
    unknown = [c for c in r.fieldnames or [] if c not in COLUMNS]
    if lacking or unknown:
      raise SystemExit(f"{path}: columns missing {lacking}, not known {unknown}; the columns are {', '.join(COLUMNS)}")
    return [{c: (row.get(c) or "").strip() for c in COLUMNS} for row in r]


def write(path: Path, rows: list[dict]) -> None:
  part = path.with_name(path.name + ".part")
  with part.open("w", newline="", encoding="utf-8") as fh:
    w = csv.DictWriter(fh, fieldnames=COLUMNS, lineterminator="\n")
    w.writeheader()
    w.writerows({c: r.get(c, "") for c in COLUMNS} for r in rows)
  part.replace(path)


class _Links(HTMLParser):
  def __init__(self):
    super().__init__()
    self.out: list[list[str]] = []
    self.open = False

  def handle_starttag(self, tag, attrs):
    if tag == "a" and (href := dict(attrs).get("href")):
      self.out.append([href, ""])
      self.open = True

  def handle_endtag(self, tag):
    if tag == "a":
      self.open = False

  def handle_data(self, data):
    if self.open:
      self.out[-1][1] += data


class Fetch:
  def __init__(self, script: str | Path, fetcher=None):
    self.dir = Path(script).resolve().parent
    self.manifest = self.dir / "manifest.csv"
    self.rows = {(r["url"], r["election"]): r for r in (read(self.manifest) if self.manifest.exists() else [])}
    self.got = self.failed = 0
    if fetcher is None:
      from ecform20.imp.lib.http import Fetcher
      from ecform20.imp.lib.settings import load_settings
      from ecform20.state import find_root
      fetcher = Fetcher(load_settings(find_root(self.dir) / "import" / "config"))
    self.fetcher = fetcher

  def page(self, url: str) -> str:
    status, body, error, _ = self.fetcher.fetch(url)
    if body is None:
      raise SystemExit(f"{url}: {error or status}")
    return body.decode("utf-8", "replace")

  def links(self, url: str, pattern: str = r"\.pdf$") -> list[tuple[str, str]]:
    """(address, words) of the page's links whose address, without what follows a ?, fits the pattern; each once."""
    p = _Links()
    p.feed(self.page(url))
    out: dict[str, str] = {}
    for href, text in p.out:
      full = urljoin(url, href.strip())
      if re.search(pattern, unquote(urlparse(full).path), re.I):
        out.setdefault(full, re.sub(r"\s+", " ", text).strip())
    return list(out.items())

  def get(self, url: str, election: str, **words: str) -> bool:
    """One file into files/<election>/, and its line in the manifest; True when it is here."""
    row = {"url": url, "election": election, **{k: str(v) for k, v in words.items()}}
    if unknown := set(row) - set(COLUMNS):
      raise ValueError(f"not a manifest's column: {sorted(unknown)}")
    old = self.rows.get((url, election))
    if old and old["path"] and (self.dir / old["path"]).is_file():
      self.rows[(url, election)] = {**old, **row}
      return True
    status, body, error, _ = self.fetcher.fetch(url)
    if body is not None and not body.strip():
      body, error = None, "an empty file"
    if body is not None and url.lower().split("?")[0].endswith(".pdf") and b"%PDF-" not in body[:1024]:
      body, error = None, "not a PDF (a web page in its place?)"
    if body is None:
      row["error"] = error or f"HTTP {status}"
      self.failed += 1
      print(f"  not fetched: {url}: {row['error']}", flush=True)
    else:
      name = re.sub(r"[^\w.-]+", "_", unquote(urlparse(url).path).rsplit("/", 1)[-1]) or "file"
      unit = f"ac{row['ac_no']}_" if row.get("ac_no") else f"pc{row['pc_no']}_" if row.get("pc_no") else ""
      taken = {r["path"] for r in self.rows.values()}
      rel, n = f"files/{election}/{unit}{name}", 2
      while rel in taken or (self.dir / rel).exists():
        rel, n = f"files/{election}/{unit}{n}_{name}", n + 1
      dest = self.dir / rel
      dest.parent.mkdir(parents=True, exist_ok=True)
      part = dest.with_name(dest.name + ".part")
      part.write_bytes(body)
      part.replace(dest)
      row["path"] = rel
      self.got += 1
    self.rows[(url, election)] = row
    write(self.manifest, list(self.rows.values()))
    return bool(row.get("path"))

  def done(self) -> None:
    write(self.manifest, list(self.rows.values()))
    here = sum(bool(r.get("path")) for r in self.rows.values())
    print(f"fetch: {self.got} fetched now, {self.failed} not given; {here} of {len(self.rows)} files here ({self.manifest})\n"
          f"next: make add FROM=import/fetch/{self.dir.name}")
