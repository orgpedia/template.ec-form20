"""``make pdfinfo``: a quick, approximate picture of each PDF here (import.md §I3, §I6); the one writer of pdfinfos.

Read with pypdfium2 only (from cabsec2, as orgpedia/mahgetNewGRs3 does): pages, words, pages with images, pages whose
images cover at least half the page (the estimate of pages needing OCR), and the fonts that have words with their
words by script. It measures, never decides: ``download`` has already opened every file and kept only valid ones
(§I7 rule 4); a file pdfinfo cannot measure is ``failed`` in pdfinfos only. A source not a PDF has no line.
``--force``: measure again.
"""

from __future__ import annotations

import ctypes
import unicodedata
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import pypdfium2 as pdfium
import pypdfium2.raw as raw

from ecform20.imp.lib.infos import InfoStore, now_utc
from ecform20.imp.lib.keys import election_of
from ecform20.imp.lib.paths import Paths
from ecform20.imp.lib.runlog import Budget

SAVE_EVERY = 50
LARGE_IMAGE_SHARE = 0.5
SHAPE_FIELDS = ("page_count", "word_count", "pages_with_images", "pages_with_large_images", "fonts")


class PdfProblem(Exception):
    def __init__(self, kind: str, detail: str = ""):
        super().__init__(f"{kind}: {detail}" if detail else kind)
        self.kind = kind


def _char_script(ch: str) -> str | None:
    """The Unicode script of a letter or mark, from its name ('DEVANAGARI LETTER KA' → 'Devanagari'); else None."""
    if not (ch.isalpha() or unicodedata.category(ch).startswith("M")):
        return None
    name = unicodedata.name(ch, "")
    return name.split(" ", 1)[0].title() if name else None


def word_script(word: str) -> str:
    scripts = Counter(s for s in map(_char_script, word) if s)
    return scripts.most_common(1)[0][0] if scripts else "Other"


def _font_name(font) -> str:
    size = raw.FPDFFont_GetBaseFontName(font, None, 0)
    if size <= 1:
        return ""
    buffer = ctypes.create_string_buffer(size)
    raw.FPDFFont_GetBaseFontName(font, buffer, size)
    return buffer.value.decode("utf-8", "replace")


def _page_images(page, bbox: tuple[float, float, float, float]) -> tuple[bool, bool]:
    left, bottom, right, top = bbox
    page_area = max((right - left) * (top - bottom), 1e-9)
    covered, any_image = 0.0, False
    for obj in page.get_objects(filter=[raw.FPDF_PAGEOBJ_IMAGE], max_depth=15):
        any_image = True
        l, b, r, t = obj.get_bounds()
        covered += max(0.0, min(r, right) - max(l, left)) * max(0.0, min(t, top) - max(b, bottom))
    return any_image, covered >= LARGE_IMAGE_SHARE * page_area


def _page_words(textpage, fonts: dict[str, dict], font_names: dict[int, str]) -> int:
    count = textpage.count_chars()
    words = 0
    word: list[str] = []
    word_font = ""

    def flush() -> None:
        nonlocal words, word, word_font
        if word:
            words += 1
            if word_font:
                entry = fonts.setdefault(word_font, {"name": word_font, "word_count": 0, "script_word_counts": Counter()})
                entry["word_count"] += 1
                entry["script_word_counts"][word_script("".join(word))] += 1
        word, word_font = [], ""

    for index in range(count):
        code = raw.FPDFText_GetUnicode(textpage, index)
        ch = chr(code) if 0 < code < 0x110000 else " "
        if ch.isspace() or ch in "￾￿":
            flush()
            continue
        if not word:
            obj = raw.FPDFText_GetTextObject(textpage, index)
            font = raw.FPDFTextObj_GetFont(obj) if obj else None
            if font:
                key = ctypes.cast(font, ctypes.c_void_p).value or 0
                if key not in font_names:
                    font_names[key] = _font_name(font)
                word_font = font_names[key]
        word.append(ch)
    flush()
    return words


def measure(path: Path) -> dict:
    """The pdfinfo fields of one PDF; raises PdfProblem for a file that cannot be measured."""
    if path.stat().st_size == 0:
        raise PdfProblem("empty", "0 bytes")
    try:
        pdf = pdfium.PdfDocument(str(path))
    except pdfium.PdfiumError as exc:
        raise PdfProblem("corrupt", f"does not open: {exc}") from exc
    try:
        page_count = len(pdf)
        if page_count == 0:
            raise PdfProblem("empty", "no pages")
        fonts: dict[str, dict] = {}
        font_names: dict[int, str] = {}
        word_count = pages_with_images = pages_with_large_images = 0
        for index in range(page_count):
            page = pdf[index]
            try:
                has_image, large = _page_images(page, page.get_bbox())
                pages_with_images += has_image
                pages_with_large_images += large
                textpage = page.get_textpage()
                try:
                    word_count += _page_words(textpage, fonts, font_names)
                finally:
                    textpage.close()
            finally:
                page.close()
    except PdfProblem:
        raise
    except Exception as exc:  # pdfium failing on a page
        raise PdfProblem("corrupt", f"breaks while read: {type(exc).__name__}: {exc}") from exc
    finally:
        pdf.close()
    font_list = sorted(fonts.values(), key=lambda f: (-f["word_count"], f["name"]))
    for entry in font_list:
        entry["script_word_counts"] = dict(entry["script_word_counts"].most_common())
    return {"page_count": page_count, "word_count": word_count, "pages_with_images": pages_with_images,
            "pages_with_large_images": pages_with_large_images, "fonts": font_list}


def _measure_one(path: str) -> tuple[str, dict | None, str]:
    try:
        return path, measure(Path(path)), ""
    except PdfProblem as problem:
        return path, None, str(problem)


def run(paths: Paths, only: str | None = None, max_records: int = 0, budget_seconds: float = 0,
        force: bool = False, workers: int = 1) -> Counter:
    store = InfoStore(paths).load(kinds=("urlinfos", "downloadinfos", "pdfinfos"))
    todo: dict[str, str] = {}
    for key in store.keys():
        if only and election_of(key) != only:
            continue
        dl = store.get("downloadinfos", key)
        if not dl or dl.get("status") != "success" or (dl.get("format") or "pdf") != "pdf":
            continue
        path = paths.pdf(store.get("urlinfos", key)["record_date"], key)
        if not path.exists():
            continue
        pdf = store.get("pdfinfos", key)
        fresh = pdf and pdf.get("status") == "success" and all(f in pdf for f in SHAPE_FIELDS) \
            and (pdf.get("updated_at_utc") or "") >= (dl.get("updated_at_utc") or "")
        if force or not fresh:
            todo[str(path)] = key
    keys = sorted(todo.items(), key=lambda kv: kv[1], reverse=True)
    if max_records:
        keys = keys[:max_records]
    counts: Counter = Counter(selected=len(keys))
    print(f"pdfinfo: {len(keys)} PDFs to measure", flush=True)
    budget = Budget(budget_seconds)
    with ProcessPoolExecutor(max_workers=max(1, workers)) as pool:
        for done, (path, fields, error) in enumerate(pool.map(_measure_one, [p for p, _ in keys]), 1):
            key = todo[path]
            row = store.row("pdfinfos", key)
            row.update(updated_at_utc=now_utc())
            if fields is None:
                row.update(status="failed", error=error)
                counts["could not measure"] += 1
                print(f"[{done}/{len(keys)}] {key}: {error}", flush=True)
            else:
                row.update(status="success", error="", **fields)
                counts["measured"] += 1
            store.put("pdfinfos", row)
            if done % SAVE_EVERY == 0:
                store.save()
                print(f"[{done}/{len(keys)}] measured", flush=True)
            if budget.spent():
                counts["left for the next run (budget spent)"] = len(keys) - done
                pool.shutdown(cancel_futures=True)
                break
    counts["files written"] = store.save()
    return counts
