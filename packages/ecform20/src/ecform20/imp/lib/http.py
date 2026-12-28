"""Requests to the publishers (import.md §I7 rule 1): one at a time, a random pause before each.

Two clients, chosen by host in settings.yml (``publisher.clients``):

* ``requests``: the default (the districts' S3WaaS CDN, their sites, Google Drive);
* ``chrome``: the installed Google Chrome through Playwright, for ceoelection.maharashtra.gov.in, whose TLS
  macOS's own libraries are refused by: a page of the site is opened once, and each file fetched from it with the
  browser's ``fetch()``; popups are closed and dialogs dismissed, so nothing blocks a run (from maheci's
  download_form20_chrome.py).

A Google Drive link is made a direct download (from maheci's download_form20.py). Never raises: a page or a file
that fails is an answer with its error, and the run goes on.
"""

from __future__ import annotations

import atexit
import base64
import random
import re
import tempfile
import time
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import certifi
import requests

FETCH_JS = """async (url) => {
  const c = new AbortController(); const t = setTimeout(() => c.abort(), %d);
  try {
    const r = await fetch(url, {signal: c.signal, cache: 'no-store', credentials: 'include'});
    if (!r.ok) return {status: r.status};
    const buf = new Uint8Array(await r.arrayBuffer());
    let bin = ''; const CH = 0x8000;
    for (let i = 0; i < buf.length; i += CH) bin += String.fromCharCode.apply(null, buf.subarray(i, i + CH));
    return {status: r.status, b64: btoa(bin), url: r.url};
  } catch (e) { return {status: 0, error: String(e)}; }
  finally { clearTimeout(t); }
}"""


def drive_url(url: str) -> str:
    """A Google Drive link → its direct-download link; any other URL as it is."""
    if "drive.google.com" not in url:
        return url
    q = parse_qs(urlparse(url).query)
    fid = (q.get("id") or [None])[0]
    if not fid:
        m = re.search(r"/d/([^/]+)", url)
        fid = m.group(1) if m else None
    return f"https://drive.usercontent.google.com/download?id={fid}&export=download&confirm=t" if fid else url


def certificates() -> str:
    """certifi's roots, and more_certificates.pem's links to them, in one file: every site is still verified."""
    both = Path(certifi.where()).read_bytes() + b"\n" + Path(__file__).with_name("more_certificates.pem").read_bytes()
    with tempfile.NamedTemporaryFile(prefix="ecform20-", suffix=".pem", delete=False) as fh:
        fh.write(both)
    atexit.register(Path(fh.name).unlink, missing_ok=True)
    return fh.name


class Fetcher:
    def __init__(self, settings, session: requests.Session | None = None, sleep=time.sleep):
        self.settings = settings
        self.session = session or requests.Session()
        if session is None:
            self.session.verify = certificates()
        self.session.headers.update({"User-Agent": settings.user_agent})
        self.sleep = sleep
        self._pw = self._browser = self._page = None
        self._origin = None

    def client_for(self, url: str) -> str:
        return self.settings.clients.get(urlparse(url).netloc, "requests")

    def fetch(self, url: str) -> tuple[int | None, bytes | None, str, str]:
        """(HTTP status, body, error, the URL that answered)."""
        self.sleep(random.uniform(*self.settings.pause_seconds))
        target = drive_url(url)
        if self.client_for(url) == "chrome":
            return self._chrome(target)
        try:
            response = self.session.get(target, timeout=self.settings.timeout_seconds, allow_redirects=True)
        except requests.Timeout:
            return None, None, "timeout", target
        except requests.RequestException as exc:
            return None, None, f"{type(exc).__name__}: {exc}"[:300], target
        if response.status_code != 200:
            return response.status_code, None, f"HTTP {response.status_code}", response.url
        return 200, response.content, "", response.url

    # -- the installed Chrome
    def _chrome(self, url: str) -> tuple[int | None, bytes | None, str, str]:
        try:
            page = self._chrome_page(url)
            result = page.evaluate(FETCH_JS % int(self.settings.timeout_seconds * 1000), url)
        except Exception as exc:  # Playwright missing, Chrome missing, the page gone
            return None, None, f"chrome: {type(exc).__name__}: {exc}"[:300], url
        status = result.get("status") or None
        if status != 200 or not result.get("b64"):
            return status, None, result.get("error") or f"HTTP {status}", url
        return 200, base64.b64decode(result["b64"]), "", result.get("url") or url

    def _chrome_page(self, url: str):
        if self._page is None:
            from playwright.sync_api import sync_playwright

            self._pw = sync_playwright().start()
            self._browser = self._pw.chromium.launch(headless=True, channel="chrome")
            context = self._browser.new_context(accept_downloads=False)
            self._page = context.new_page()
            self._page.on("dialog", lambda d: d.dismiss())
            context.on("page", lambda p: p.close() if p is not self._page else None)
            self._page.set_default_timeout(self.settings.timeout_seconds * 1000 + 30000)
        origin = "{0.scheme}://{0.netloc}/".format(urlparse(url))
        if origin != self._origin:  # fetch() from a page of the same site
            try:
                self._page.goto(origin, wait_until="domcontentloaded")
            except Exception:
                pass
            self._origin = origin
        return self._page

    def close(self) -> None:
        try:
            if self._browser is not None:
                self._browser.close()
            if self._pw is not None:
                self._pw.stop()
        finally:
            self._pw = self._browser = self._page = None
