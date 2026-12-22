"""The import part's rules that code can show (import.md §I11: what import_check cannot check, the tests show)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from ecform20.imp.download import check_bytes, sniff
from ecform20.imp.lib.hashes import sha1_b32_bytes, to_b32, to_hex
from ecform20.imp.lib.infos import InfoError, InfoStore
from ecform20.imp.lib.keys import KEY_RE, RecordKeys, constituencies_of, unit
from ecform20.imp.lib.paths import Paths
from ecform20.imp.lib.settings import load_settings

# the template's settings (import/config/settings.yml.jinja), rendered as copier would for Maharashtra
TEMPLATE = Path(__file__).resolve().parents[3] / "template" / "import" / "config" / "settings.yml.jinja"


def rendered(tmp_path: Path) -> Path:
    import re
    text = TEMPLATE.read_text().split("\n", 1)[1]
    text = text.replace("{{ state }}", "mah")
    text = re.sub(r"\{\{ \(s\.publisher.*?clients.*?\}\}", "{}", text)
    text = re.sub(r"\{\{ \(s\.publisher.*?user_agent.*?\}\}", "Mozilla/5.0 test", text)
    assert "{{" not in text and "{%" not in text
    (tmp_path / "settings.yml").write_text(text)
    return tmp_path


def test_keys():
    rk = RecordKeys(Path("/nowhere"), "mah")
    assert rk.make_key("ge-2024", "216") == "mah.ge-2024.ac216.form20"
    assert rk.make_key("ge-2019", "081") == "mah.ge-2019.ac81.form20"
    assert rk.make_key("ae-2024", "240-243") == "mah.ae-2024.ac240-243.form20"
    assert rk.make_key("ae-2024", "00") is None
    assert unit("") is None
    assert constituencies_of("240-243") == [240, 241, 242, 243]
    assert KEY_RE.match("mah.ae-2024.ac223-v1.form20") and not KEY_RE.match("mah.ac2024.ac210.form20")


def test_record_keys_of_another_state(tmp_path):
    (tmp_path / "record_keys.yml").write_text("by_url:\n  http://x: kar.ae-2023.ac1.form20\n")
    with pytest.raises(ValueError):
        RecordKeys(tmp_path, "mah")


def test_settings_shape(tmp_path):
    s = load_settings(rendered(tmp_path))
    assert s.layout == "zips" and s.dataset == "Orgpedia/ec-form20" and s.domains == "mah"
    assert s.pause_seconds[0] >= 1
    assert s.ar("identifier_prefix", "") == "in.elections."


def test_settings_refuses_unknown(tmp_path):
    (tmp_path / "settings.yml").write_text("domains: none\narchive_on: true\n")
    with pytest.raises(ValueError):
        load_settings(tmp_path)


def test_hash_forms():
    b32 = sha1_b32_bytes(b"x")
    assert to_b32(to_hex(b32)) == b32 and len(b32) == 32


def test_check_bytes():
    assert check_bytes(b"") == ("empty", None, "0 bytes")
    assert check_bytes(b"<html>not found</html>")[0] == "corrupt"
    assert check_bytes(b"%PDF-1.4 broken")[0] == "corrupt"
    assert sniff(b"\x89PNG\r\n\x1a\n....") == "png"


def test_paths_by_election():
    p = Paths(Path("/r"), "mah")
    assert p.pdf_rel("2024-11-23", "mah.ae-2024.ac210.form20") == "pdfs/mah/form20/ae-2024/mah.ae-2024.ac210.form20.pdf"
    assert p.zip_rel("mah.ae-2024.ac210.form20") == "pdfs/mah/form20/ae-2024.zip"
    assert p.infos_rel("urlinfos", "ae-2024") == "infos/mah/form20/ae-2024/urlinfos.jsonl"
    assert p.pdfs_txt.name == "downloads.txt"
    with pytest.raises(ValueError):
        p.pdf_rel(None, "mah.ae-2024.ac210.form20", domain="kar")


def test_infos_one_writer(tmp_path):
    paths = Paths(tmp_path, "mah")
    store = InfoStore(paths)
    key = "mah.ae-2024.ac210.form20"
    with pytest.raises(InfoError):
        store.put("downloadinfos", {"record_key": key, "status": "success"})   # no urlinfo yet
    store.put("urlinfos", {"record_key": key, "record_date": "2024-11-23"})
    assert store.status("downloadinfos", key) == "not_attempted" and store.get("downloadinfos", key) is None
    store.save()
    assert not (tmp_path / "import/infos/mah/form20/ae-2024/downloadinfos.jsonl").exists()  # no line until its program writes one
    with pytest.raises(InfoError):
        store.put("urlinfos", {"record_key": key, "record_date": "2025-01-01"})  # record_date is set once
    line = json.loads((tmp_path / "import/infos/mah/form20/ae-2024/urlinfos.jsonl").read_text())
    assert line["record_key"] == key
    assert InfoStore(paths).load().get("urlinfos", key)["record_date"] == "2024-11-23"


def test_infos_by_election(tmp_path):
    """Two elections of one year are two files, beside their sources; a line in another election's file is refused."""
    paths = Paths(tmp_path, "mah")
    store = InfoStore(paths)
    for key, day in (("mah.ge-2009.ac1.form20", "2009-05-16"), ("mah.ae-2009.ac1.form20", "2009-10-22")):
        store.put("urlinfos", {"record_key": key, "record_date": day})
        store.put("pdfinfos", {"record_key": key, "status": "success"})
    assert store.save() == 4
    infos = tmp_path / "import/infos/mah/form20"
    assert sorted(p.relative_to(infos).as_posix() for p in infos.rglob("*.jsonl")) == [
        "ae-2009/pdfinfos.jsonl", "ae-2009/urlinfos.jsonl", "ge-2009/pdfinfos.jsonl", "ge-2009/urlinfos.jsonl"]
    loaded = InfoStore(paths).load()
    assert loaded.status("pdfinfos", "mah.ae-2009.ac1.form20") == "success"
    (infos / "ge-2009/urlinfos.jsonl").write_text((infos / "ae-2009/urlinfos.jsonl").read_text())
    with pytest.raises(InfoError):
        InfoStore(paths).load()
