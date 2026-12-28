"""add: a fetch's files taken into a state's repository beside those there; and fetching's helper."""

import csv
import json

import pytest

from ecform20 import add
from ecform20.imp import fetching, take_downloads
from ecform20.state import _load, load_state
from test_take_downloads import STATE, data


@pytest.fixture
def repo(tmp_path):
  _load.cache_clear()
  r = tmp_path / "tn-form20"
  (r / "import/config").mkdir(parents=True)
  (r / "state.yml").write_text(STATE)
  take_downloads.run(r, data(tmp_path), "copy", hash_=True)
  return r


def fetched(repo, lines, files):
  d = repo / "import/fetch/new"
  (d / "files").mkdir(parents=True, exist_ok=True)
  for name, body in files.items():
    (d / "files" / name).write_bytes(body)
  with (d / "manifest.csv").open("w", newline="") as fh:
    w = csv.DictWriter(fh, fetching.COLUMNS)
    w.writeheader()
    w.writerows(lines)
  return d


def test_new_files_beside_those_there(repo):
  before = (repo / "import/config/form20/manifests/ae-2021.csv").read_text()
  d = fetched(repo, [
    dict(election="ae-2021", ac_no="1", url="http://s/AC001.pdf", path="files/a.pdf"),          # the same address, the same bytes
    dict(election="ae-2021", ac_no="1", url="http://other/1.pdf", path="files/a.pdf"),          # another address, the same bytes
    dict(election="ae-2021", ac_no="1", url="http://s/AC001b.pdf", path="files/changed.pdf"),   # the same address, another file
    dict(election="ae-2021", ac_no="1", url="http://s/new1.pdf", path="files/b.pdf"),           # a third file of constituency 1
    dict(election="ae-2021", ac_no="3", url="http://s/AC003.pdf", path="files/c.pdf"),          # listed before, not given then
    dict(election="ae-2026", ac_no="7", url="http://s/7.pdf", path="files/d.pdf", counted_on="2026-05-04"),
    dict(election="ae-2026", url="http://s/x.pdf", path="files/e.pdf", link_text="All seats"),
    dict(election="ae-2026", ac_no="8", url="http://s/8.pdf", error="HTTP 404"),
    dict(election="rev-2026-10-29", form="pslist", ac_no="7", url="http://s/l7.pdf", path="files/l.pdf")],
    {"a.pdf": b"%PDF one", "changed.pdf": b"%PDF TWO!", "b.pdf": b"%PDF three", "c.pdf": b"%PDF c", "d.pdf": b"%PDF d",
     "e.pdf": b"%PDF e", "l.pdf": b"%PDF l"})
  st = load_state(repo)
  got = add.take(st, d)
  assert [(r["record_key"], r["what"]) for r in got] == [
    ("tn.ae-2021.ac1.form20", "here already"), ("tn.ae-2021.ac1.form20", "here already"),
    ("tn.ae-2021.ac1-2.form20", "changed"), ("tn.ae-2021.ac1-3.form20", "new, a second file"),
    ("tn.ae-2021.ac3.form20", "new"), ("tn.ae-2026.ac7.form20", "new"), ("tn.ae-2026.p1.form20", "new, a serial"),
    ("", "not given"), ("tn.rev-2026-10-29.ac7.pslist", "new")]
  assert st.pdf("tn.ae-2021.ac1-2.form20").read_bytes() == b"%PDF two"  # not replaced
  assert st.pdf("tn.ae-2026.ac7.form20").read_bytes() == b"%PDF d"
  assert (repo / "import/pdfs/tn/pslists/rev-2026-10-29/tn.rev-2026-10-29.ac7.pslist.pdf").exists()
  urls = {r["record_key"]: r for p in (repo / "import/infos/tn/form20").glob("*/urlinfos.jsonl")
          for r in map(json.loads, p.read_text().splitlines())}
  assert urls["tn.ae-2026.ac7.form20"]["record_date"] == "2026-05-04"
  manifest = (repo / "import/config/form20/manifests/ae-2021.csv").read_text()
  assert manifest.startswith(before) and len(manifest.splitlines()) == len(before.splitlines()) + 2
  keys = (repo / "import/config/form20/record_keys.yml").read_text()
  assert "ac1-2.form20" in keys and "'http://s/new1.pdf': tn.ae-2021.ac1-3.form20" in keys
  import yaml
  assert yaml.safe_load(keys)["by_url"]["http://s/x.pdf"] == "tn.ae-2026.p1.form20"
  again = add.take(st, d)  # run again: nothing new
  assert {r["what"] for r in again} == {"here already", "changed", "not given"}
  assert (repo / "import/config/form20/manifests/ae-2021.csv").read_text() == manifest


def test_the_first_downloads_taken_again_keep_what_was_added(repo, tmp_path):
  st = load_state(repo)
  add.take(st, fetched(repo, [dict(election="ae-2021", ac_no="1", url="http://s/new1.pdf", path="files/b.pdf")], {"b.pdf": b"%PDF three"}))
  conf = repo / "import/config/form20"
  before = [(conf / f).read_text() for f in ("manifests/ae-2021.csv", "record_keys.yml")]
  c = take_downloads.run(repo, tmp_path / "data_ec_form20/tnform20/data", "copy", hash_=True)
  assert (conf / "manifests/ae-2021.csv").read_text() == before[0]
  assert "'http://s/new1.pdf': tn.ae-2021.ac1-3.form20" in (conf / "record_keys.yml").read_text()
  assert not any("not given now" in k for k in c)


def test_a_bad_list_takes_nothing(repo):
  st = load_state(repo)
  good = dict(election="ae-2026", ac_no="7", url="u", path="files/a.pdf")
  for bad in (dict(election="2026", path="files/a.pdf"), dict(election="ae-2026", path="files/none.pdf"),
              dict(election="ae-2026", path="../../../state.yml"), dict(election="ae-2026", form="x", path="files/a.pdf")):
    with pytest.raises(SystemExit):
      add.take(st, fetched(repo, [good, bad], {"a.pdf": b"%PDF a"}))
  assert not st.pdf("tn.ae-2026.ac7.form20").exists()


def test_the_lists_a_person_keeps_stay_readable(tmp_path):
  from ecform20.imp.lib import manifests
  p = tmp_path / "ae-2024.csv"
  manifests.write_manifest(p, [dict(ac_no="1", url="u1")])
  add.add_to_manifest(p, [dict(record_key="k", election="ae-2024", ac_no="2", url="u2", source_page="s", link_text="two")], "form20")
  rows = manifests.read_manifest(p)
  assert [(r["ac_no"], r["url"], r["note"]) for r in rows] == [("1", "u1", ""), ("2", "u2", "two")]


class Site:
  pages = {"http://s/list": b'<a href="f/12-X.pdf?v=1">12-<b>X</b></a><a href="/y.html">y</a><a href="13.pdf">13</a><a href="13.pdf">again</a>',
           "http://s/f/12-X.pdf?v=1": b"%PDF-twelve", "http://s/13.pdf": b"<html>login</html>"}
  asked: list[str] = []

  def fetch(self, url):
    self.asked.append(url)
    body = self.pages.get(url)
    return (200, body, "", url) if body else (404, None, "HTTP 404", url)


def test_fetching(tmp_path):
  d = tmp_path / "import/fetch/x"
  d.mkdir(parents=True)
  for _ in range(2):
    f = fetching.Fetch(d / "fetch.py", Site())
    for url, text in f.links("http://s/list"):
      f.get(url, election="ae-2026", ac_no=text.split("-")[0], link_text=text)
    f.done()
  rows = fetching.read(d / "manifest.csv")
  assert [(r["ac_no"], r["path"], r["error"][:9]) for r in rows] == [("12", "files/ae-2026/ac12_12-X.pdf", ""), ("13", "", "not a PDF")]
  assert (d / rows[0]["path"]).read_bytes() == b"%PDF-twelve"
  assert Site.asked.count("http://s/f/12-X.pdf?v=1") == 1  # not fetched again


def test_one_file_given_for_two_constituencies_is_not_read_twice(repo):
  st = load_state(repo)
  d = fetched(repo, [dict(election="ae-2026", ac_no="7", url="u7", path="files/a.pdf")], {"a.pdf": b"%PDF one"})
  lines = add.take(st, d)
  task = st.task("build_doc_")
  (task / "output").mkdir(parents=True)
  (task / "output/tn.ae-2021.ac1.form20.pdf.status.json").write_text('{"status": "done"}')
  same = add.twins(st, task, [lines[0]["record_key"]])
  assert same == {"tn.ae-2026.ac7.form20": "tn.ae-2021.ac1.form20"}
  add.results(st, task, lines, same)
  assert lines[0]["status"] == "same file" and "ac1.form20" in lines[0]["why"]


def test_a_site_is_verified_with_the_links_to_the_known_roots(tmp_path):
  import ssl

  from ecform20.imp.lib import http
  bundle = http.certificates()
  text = open(bundle, encoding="utf-8").read()
  assert text.count("BEGIN CERTIFICATE") > 100
  ctx = ssl.create_default_context(cafile=bundle)
  assert any("Root YR" in str(c["subject"]) for c in ctx.get_ca_certs())
