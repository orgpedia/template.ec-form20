# template.ec-form20: a State's Form 20 Repository from One Template

**Version:** 0.15 (December 28, 2026: the first check-in, this repository public, then Kerala, §E18; what `make add` could clash with, §E16a; the site's mark for polling-station lists, §E18; a state with no Form read is checked in too, §E8; 0.14 new data in two steps, `import/fetch/` and `make add`, §E16a; 0.13 the run and check-in scripts and the program for the lists are here, `scripts/`, §E0; `ecform20 layout`, §E8; only what is read is packed, §E8; the old downloads all in the states' `import/`, §E16; every state packaged again, §E18; 0.12 how to run it, §E0; the status and known problems, §E18; what is outside the template, §E19; 0.11 Maharashtra `mh`, Karnataka `ka`, Gujarat `gj`, Telangana `tg`, §E14; every state laid out for check-in, §E17; 0.10 scans with a scanner's text read, §E7.3; the three checks, §E7.8; Lok Sabha 2014 by booth, §E7.9; the votes as CSV files served from GitHub, §E7.10; what goes to git and what to the dataset, §E8; the flow for every state with Forms, §E17; 0.9 Odisha's, Andhra Pradesh's, Karnataka's, Punjab's and Bihar's settings, §E7.6, §E7.7; 0.8 twelve more states' flows, §E14; 0.7 Karnataka's flow, the footer over the table, §E7.6; 0.6 every state's downloads taken as far as import/, §E16; 0.5 the lists of polling stations of Assembly 2024 laid out; 0.4 two domains below the state, form20 and pslists; 0.3 the infos beside the sources; 0.2 the template and its code built, §E15; 0.1 the first draft, from `mahform20` as it was built and run, December 8 to 18,
now `mahform20_old`, and from `template.mahdept`, whose shape this template copies) · @Mukund

**What it is:** the template every state's Form 20 repository is made from, with the code they share. A state's
repository (`mh-form20` for Maharashtra, `ka-form20` for Karnataka, …) takes the Form 20s of that state's
elections (the final result sheet: every candidate's votes at every polling station), keeps a record of each, reads
each into a GovDoc file, and publishes the sources and the GovDoc files to one HuggingFace dataset, **`Orgpedia/ec-form20`**,
in a folder of its own. The template is to the state repositories what `template.mahdept` is to the Maharashtra
departments' repositories, and `Orgpedia/ec-form20` what `Orgpedia/mahGRs` is to them.

**Builds on:** `orgpedia/doc` `specs/import.md` 1.2 (the import part), `specs/docflow.md` Part N 1.8 (the repository,
§N21–§N35) and Part P (the pipeline), `specs/govdoc.md` 3.7 (the format); `template.mahdept`'s spec (§G1–§G13) for the
folders, the make targets and the sync with the dataset. Where this spec and those differ, they win, except where §E13
says otherwise. Sections are numbered §E1, §E2…

**The first state's history** (the trials, the run, the numbers, every decision as it was taken) is in
`mahform20_old/SPEC.md` (0.6, §F6.2a–§F6.2c, §F14); this spec says what is decided and built, and moves to the
template what every state shares.

---

## E0. How to run it

On one Mac, with this repository's `scripts/`. Their folders are set in one place, `scripts/env.sh`: the states' repositories (`EC`, the folder this one is in), the runs'
own files (`WORK`, `EC/text_run`: lists, marks of what is done, logs, the environment; never in git) and the environment (`VENV`). The make targets of §E6 do the same for one
state, but `make install` cannot work yet: the tag it pins (`template_tag`, `v0.1.0`) does not exist (§E18).

**Needed first:** macOS with an APFS disk (files are cloned), `uv`, `copier`; `gh` signed in, to make repositories; beside `ec-form20/` in `~/orgpedia/`:
`ec-stats/` (the official votes, a repository of its own, used to verify), `doc/` and `unipdf/`; `mh-form20/.env` (`HF_TOKEN` and IndicOCR's
settings, used for every state); `~/.modal.toml` for the OCR's workspace (§E8).

| | Command | What it does | Pays or sends |
|---|---|---|---|
| 1 | in `template.ec-form20/`: `copier copy --trust --defaults --data state=<code> . ../<code>-form20` | a new state's repository, once its entry is in `states.yml` | no |
| 2 | in `<code>-form20/`: `make dev`, then `make crawl download` (or `make take_downloads FROM=<a downloader's folder>`), `make pdfinfo` | the sources into `import/` | no |
| 3 | `scripts/run/lists.sh` (`--use`) | the lists of what is not read yet, from the repositories themselves: into `plan.new/` to look at, or into `plan/` | no |
| 4 | `scripts/run/text.sh` (`ka tg`, `--status`) | the text PDFs of `todo.tsv`; makes the environment the first time | no |
| 5 | `LISTS=<folder> PAY=0 scripts/run/read.sh` | one list, its scans' price only | no |
| 6 | `BUDGET=60 scripts/run/finish.sh` (`ls` or `ae`: one part; `--status`) | the scans, in the order of §E17 | **pays** |
| 7 | `scripts/checkin.sh lay` (`lay ka gj`) | each state made ready for check-in: the template's files, `export/`, `LFS/`, `csv/`, the README's tables | no |
| 8 | in `site.openboothdata/`: `make checks`, `make preview` | the three checks (§E7.8), then the site to look at | no |
| 9 | `scripts/checkin.sh status`, `scripts/checkin.sh try <code>` | what is read and where it is; `try` also commits, here only | no |
| 10 | `scripts/checkin.sh code` | this repository committed and pushed to `main` | **sends** |
| 11 | `NEW=public scripts/checkin.sh data` (`data kl br`: only these) | each state to Hugging Face, then committed and pushed to GitHub | **publishes** |
| 12 | in `site.openboothdata/`: `make publish` | the site built, committed and pushed | **publishes** |

Every script can be stopped and run again. After more OCR (6), do 7 to 9 again before 11. **Before 10 to 12 for the first time, see §E18.**

---

## E1. What it covers

| Repository | What | Writes on `Orgpedia/ec-form20` |
|---|---|---|
| `orgpedia/template.ec-form20` | this spec; the copier template (`template/`); the shared code (`packages/ecform20/`); `states.yml`, every state's settings | nothing |
| `orgpedia/<state>-form20` | one state: its manifests, its settings, its reviewers' edits, its review files, its status records; no code | `pdfs/<state>/`, `infos/<state>/`, `govdocs/<state>/`, `responses/<state>/`, `crawl/<state>/` |
| `orgpedia/doc` | docflow, GovDoc, Studio: generic, nothing about Form 20 in them | nothing |

* **A state is a domain** (import.md §I2a): its two- or three-letter code (`mh`, `ka`) is the domain on the
  dataset, the first part of every key (§E4) and the repository's name.
* **One writer a state:** only `<state>-form20` writes the state's folders on the dataset; no repository writes
  another state's (docflow §N24). A repository reads another state's files only through the dataset.
* **The first state:** `mh-form20`, made from this template, with `mahform20_old`'s work moved in (§E11).

## E2. Where the code lives

As `template.mahdept` §G1a: **a state's repository holds no code.** It holds its settings (`state.yml`,
`import/config/`, each task's `flow.yml`), its manifests, its reviewers' edits (`conf/`), its review files, its
samples and its status records. The code is in one of two places:

| Where | What |
|---|---|
| `orgpedia/doc` (`govdoc`, `govdoc-flow`, `govdoc-studio`) | the runner, the batch calls and their cost (`docflow run --batches`), the GovDoc format, Studio, the generic tasks (`pdf_words`, `text_layer_kind`, `ruled_lines`, `pdftable_finder`, `pdftable_cells`, `ruled_table_check`, `import_manifest`) |
| `packages/ecform20/` (this repository) | everything about Form 20 and the dataset: the import programs (§E6), the Form 20 tasks (`f20_page_kind`, `f20_scan_tables`, `f20_check`) and their modules (`arith`, `scangrid`, `scan`), the sync with the dataset (`hf_zip`, `check_lfs`, `push`, `pull`, `sync`, `import`), the run helpers (`jobs`, `files`, `sources`, `sample`, `report`, `unread`: what is not read yet, `layout`: ready for check-in, §E8), `volume` (IndicOCR's answers read from the Modal Volume, §E8) |

* **docflow and GovDoc stay generic:** nothing about Form 20, the states or `Orgpedia/ec-form20` goes in them. The
  doc repository is not changed for this template; where docflow's behaviour is changed for Form 20, it is from
  `ecform20` (`volume.py`, §E8), and said in §E13.
* **How a state gets the code:** `pyproject.toml` depends on `govdoc`, `govdoc-flow`, `govdoc-studio` and `ecform20`
  as git dependencies pinned by tag (`doc_tag`, `template_tag` in `copier.yml`); `uv.lock`, committed, records the
  exact commits. `make dev` installs the local checkouts (`../doc/packages/…`, `../template.ec-form20/packages/ecform20`,
  editable) while the code is being built; `make install` puts the pinned code back. Results kept are made with
  released code.
* **The tasks register with docflow** through the entry point `[project.entry-points."docflow.tasks"] ecform20 =
  "ecform20.tasks"`, so a flow names them as it names docflow's own.

## E3. The dataset `Orgpedia/ec-form20`

```
Orgpedia/ec-form20/
  README.md                                    the dataset card: the states, their repositories, the licences (below)
  <kind>/<state>/<form>/<election>.zip         a state's sources of one form and election, <record_key>.<ext> inside;
                                               stored (form20: the Form 20s, .pdf; pslists: the lists of polling
                                               stations, .en.xlsx and .mr.xlsx)
  <kind>/<state>/<form>/<state>_<form>_files.txt   <election>/<member>, a line a member
  <kind>/<state>/<form>/<state>_<form>_index.tsv   zip, member, first and last byte, size, SHA-1 (base32), a line a member
                                               (the kind: the files', pdfs for form20, xlsx for pslists: pdfs/mh/form20/,
                                               xlsx/mh/pslists/)
  infos/<state>/<form>/<election>/<kind>.jsonl the import's records, beside the sources, six kinds (import.md §I3):
                                               urlinfos, downloadinfos, pdfinfos, hfinfos, waybackinfos, archiveinfos
  crawl/<state>/<form>/<YYYY-MM>.zip           the listing pages as fetched (import.md §I5)
  govdocs/<state>/<form>/<task>/<election>.zip a task's GovDoc files (<record_key>.pdf.govdoc.json.zst); stored
  govdocs/<state>/<form>/<task>/<state>_<task>_files.txt, <state>_<task>_index.tsv
  responses/<state>/<form>/<task>/<YYYY-MM>.zip  a task's paid answers (IndicOCR's), a zip a month they were paid
                                               for, each member deflated (<k[:2]>/<k>.json)
  responses/<state>/<form>/<task>/<state>_<task>_responses.txt
```

* **Two domains, the state above the form** (the person's decision, December 20): a state repository holds two kinds
  of sources, the Form 20s (`form20`) and the lists of polling stations (`pslists`), each its own domain below the
  state, in every top folder here and in the repository (§E5), as `cabsec2` keeps its domains (`pdfs/<domain>/`,
  `flow/<domain>/<task>_/`, `export/<domain>/<task>/`).

* **A zip an election** (the person's decision, December 19): the partition is the election (§E4), not a month.
  Maharashtra's eight elections make eight zips of sources, from 270 MB (ge-2009) to 1.2 GB (ae-2024), and eight of
  GovDoc files (about 30 MB each), far under HuggingFace's limits (a file under 200 GB, a folder under 10,000
  entries, a repository under 100,000 files).
* **Zips are made the same way every time** (import.md §I7c, docflow §N24): stored, not compressed (PDFs and zstd
  GovDoc files are compressed already); names sorted; times fixed (1980-01-01); so an election that did not change
  packs to the same bytes and is not uploaded again. A zip, not a tar: one member is read without the rest.
* **One file read** by a range request on its zip, from the index, at the commit the index was read from
  (`resolve/<commit>/…`), checked against its SHA-1 (docflow §N30; tried December 9 on mahGRs).
* **The paid answers by the month paid, for now** (the person's decision, December 19). An answer is kept under the
  hash of its request (the strip's image), not under a Form, so which election it belongs to is known only once the
  scan step records, for each page, the answers that made it (the FYI of §E10); then the answers move to a zip an
  election (`responses/<state>/<form>/<task>/<election>.zip`). Until then a month's zip only ever gains members.
* **Not on the dataset:** the free answers (made again), docflow's batch images (deleted after a run, §E8), logs,
  Studio's cache, and anything about a person: no voter roll or anything read from one, ever, in any state's folder.
* **The dataset card** lists every state, its repository and its elections, and the licences: the sources are the
  Election Commission's and the Chief Electoral Officers' publications; IndicOCR's output (in the GovDoc files of
  scanned pages) is under the Indic Open Model License, which asks for attribution (Bodhan AI's IndicOCR) and
  share-alike.

## E4. Elections and keys

**An election's code** is its kind and year (the person's decision, December 19):

| Code | Election |
|---|---|
| `ge-<YYYY>` | a general election: the Lok Sabha |
| `ae-<YYYY>` | a state's Assembly election |
| `ab-<YYYY>`, `gb-<YYYY>` | by-elections to an Assembly, to the Lok Sabha (§E14, 0.6; `be-<YYYY>`, the first draft's code, is still accepted and not used) |
| `mc-<body>-<YYYY>` | a municipal body's general election (later: `mahform20_old/SPEC.md` §F9) |

The code is the partition on the dataset and on disk (`pdfs/mh/ge-2024.zip`, `import/pdfs/mh/ge-2024/`). A state
lists its elections in `state.yml` (§E5), each with its counting day (`counted_on`, every source's `record_date`),
its delimitation, its number of constituencies, its publisher and every name the publisher uses for it. Maharashtra's:

| Code | Election | Counted on | Was (`mahform20_old`) |
|---|---|---|---|
| `ge-2009` | Lok Sabha 2009 | 2009-05-16 | `ls2009`, partition `2009-05` |
| `ae-2009` | Assembly 2009 | 2009-10-22 | `ac2009`, `2009-10` |
| `ge-2014` | Lok Sabha 2014 | 2014-05-16 | `ls2014`, `2014-05` |
| `ae-2014` | Assembly 2014 | 2014-10-19 | `ac2014`, `2014-10` |
| `ge-2019` | Lok Sabha 2019 | 2019-05-23 | `ls2019`, `2019-05` |
| `ae-2019` | Assembly 2019 | 2019-10-24 | `ac2019`, `2019-10` |
| `ge-2024` | Lok Sabha 2024 | 2024-06-04 | `ls2024`, `2024-06` |
| `ae-2024` | Assembly 2024 | 2024-11-23 | `ac2024`, `2024-11` |

**A source's key** is `<state>.<election>.<unit>.<form>`, lower case, joined by dots (the person's decision, December
19: the election code in the key, as in the partition; December 20: the form the last part, `form20` or `pslists`,
so a polling-station list joins its Form 20 by constituency: `mh.ae-2024.ac210.pslist`, its files
`mh.ae-2024.ac210.pslist.en.xlsx` and `.mr.xlsx`):

| Source | `record_key` |
|---|---|
| Assembly 2024, 210-Kothrud | `mh.ae-2024.ac210.form20` |
| Lok Sabha 2024, the Kothrud segment of 34-Pune (a Lok Sabha Form 20 covers one Assembly segment) | `mh.ge-2024.ac210.form20` |
| One file for several constituencies (Assembly 2024: Omerga, Tuljapur, Osmanabad, Paranda) | `mh.ae-2024.ac240-243.form20` |
| A second file for one constituency (a corrigendum, a cover page uploaded apart), by a person's decision | `mh.ae-2024.ac210-2.form20` |
| An earlier version the publisher replaced, by a person's decision (`version_of` the later key, `listed: false`) | `mh.ae-2024.ac223-v1.form20` |

* **The unit** is `ac<number>`, the number without padding, as the publisher numbers it; a municipal ward `w<n>`, a
  seat `w<n><letter>`.
* **The file** is `<record_key>.pdf`; the GovDoc file `<record_key>.pdf.govdoc.json.zst`, as docflow names it after
  its source, here and on the dataset, so a reader goes from `pdfs/mh/ge-2024.zip` to
  `govdocs/mh/build_doc_/ge-2024.zip` by the name alone.
* **archive.org's item** is `in.elections.<record_key>` (only letters, digits, `.`, `-` and `_`, as archive.org
  allows). Nothing was sent to archive.org or the dataset under `mahform20_old`'s keys, so the change costs nothing.
* **The document's id** (GovDoc §2.1) is `MHF20_` and the file id today (`one_document`'s); from the key later
  (`MH_F20_GE2024_210`), when `scan_split` takes it from the source.

## E5. A state's repository

Made by `copier copy gh:orgpedia/template.ec-form20 <state>-form20`, updated by `copier update`. The layout is every
file-based collection's (docflow §N9–§N13, §N26–§N29; `template.mahdept` §G3): a task reads and writes only its own
folder, linking what it needs into its `input/`, a file each; no task links `LFS/`; GovDoc files are in a task's
`output/` until `make export` moves them to `export/<form>/<task>/` and leaves links; git holds the small things, the dataset
the large ones.

```
<state>-form20/
  .copier-answers.yml            copier's answers, committed
  state.yml                      the state's settings, rendered from states.yml (§E5a), committed
  README.md, SPEC.md             what the repository is and its status table; what this state decides for itself
  LICENSE (only mh-form20 has one: not in the template yet), makefile, pyproject.toml, uv.lock (none yet, §E18), .python-version (3.12), .gitignore, env.example
  .env                           credentials (HF_TOKEN, OCR_API_KEY, OCR_WORKSPACE_API, INDIC_REALTIME); never committed;
                                 never a Modal token of another workspace (§E8)
  LFS/ec-form20/                 the dataset's local copy, at its paths (§E3), archives only; touched only by make
                                 pull_hf, import and push_hf; everything here can be deleted and pulled again
  import/
    README.md, makefile          the import part's targets (§E6)
    config/
      settings.yml               import.md §I7d: dataset: Orgpedia/ec-form20; domains: <state>; layout: zips
      constituencies/<map>.csv   each delimitation's constituencies, by number; shared by the forms
      form20/manifests/<election>.csv   the list of Form 20s a person keeps (mahform20_old §F4.2)
      form20/record_keys.yml     a person's decisions on keys (a second file, an earlier version)
      pslists/manifests/<election>.csv   the lists of polling stations taken in (make take_pslists)
    pdfs.txt                     the sources to work on: <state>/<form>/<election>/<record_key>, a line each (make
                                 list_all); not committed; docflow input reads it (--from ../../../import)
    downloads.txt                the sources still to download (make register, make download); not committed
    <kind>/<state>/<form>/<election>/<record_key>.<ext>   (pdfs/<state>/form20/…, xlsx/<state>/pslists/…) out of
                                 the election's zip (or linked, PDFS_FROM=),
                                 checked against its SHA-1; unique by content (§E6); never committed
    infos/<state>/<form>/<election>/<kind>.jsonl   the import part's records, in git while within GitHub's
                                 limits; uploaded at each push_hf
    crawl/<form>/, logs/         not committed
  csv/                           the votes as CSV files, 2014 on (§E7.10); committed: served from GitHub
  flow/<form>/<task>/            a task of a form; form20/build_doc_: each Form 20's GovDoc file, as printed (§E7)
      README.md, src/flow.yml (rendered by copier), src/expected/ (samples, committed)
      src/data/profiles/<profile>.json   the document profile, written by make import from ecform20/profiles/;
                                 not committed
      conf/                      a person's edits, committed
      input/                     links into ../../../import/ (the sources), made by make input; committed
      output/                    <record_key…>.status.json (committed) and the GovDoc file, a file of its own until
                                 make export, then a link into ../../../export/<form>/<task>/ (committed)
      responses                  a link to ../../../export/<form>/<task>/responses/ (the paid answers); committed
      batches.json               the task's model batches and their cost; committed
      batches/                   docflow's batch images (the strips sent): deleted by make clean_images; never committed
      cache/                     free answers; not committed
      review/                    Studio's config (studio.yml), the review lists (*.docs), the reports (f20_rows.md);
                                 review/tmp/ not committed
      logs/                      not committed
  export/<form>/<task>/          the GovDoc files (moved by make export) and responses/ (the paid answers); not
                                 committed; packed into LFS/ by make push_hf
```

* **Committed:** the CSV files (`csv/`), the settings, the manifests, the edits, each task's links and status records, `batches.json`, the
  review files and samples, `uv.lock`. **Never:** the PDFs, the GovDoc files, the answers, `import/pdfs/`, `export/`,
  `LFS/`, `batches/`, `cache/`, `.env`, logs. `make check` refuses while a task's `output/` holds a GovDoc file of
  its own (not exported).
* **A status record for every PDF the flow has taken in** is in git, done, waiting or failed (18,633 on December 27). A PDF not yet given to the flow has
  its lines in `import/infos/` only; one with the same bytes as another has the other's record.
* **No path of a person's machine** in anything committed or sent: `ecform20 layout` takes them out of the GovDoc files and the status records (`make export` ends with it).
* **The repository's own,** never touched by `copier update`: `state.yml`'s decisions, `import/config/<form>/`
  (manifests, `record_keys.yml`), `conf/`, `src/expected/`, each task's `input/` and `output/`, `batches.json`, `SPEC.md`.

### E5a. `states.yml` and `state.yml`

`states.yml` (this repository) holds every state's settings; `copier` renders a state's into its `state.yml`:

```yaml
mh:
  name: Maharashtra
  repository: orgpedia/mh-form20
  doc_type: mh_form20
  id_prefix: MHF20_
  portal: mahform20              # the old code, kept: see below
  flow: true
  publisher:
    clients: {ceoelection.maharashtra.gov.in: chrome}   # the site refuses macOS's TLS; the installed Chrome works
  delimitations: [mh_2008]
  elections:
    ge-2024: {house: lok_sabha, counted_on: 2024-06-04, delimitation: mh_2008, constituencies: 288, publisher: ceo,
              names: [LokSabha2024, ls2024, "2024-06"]}
    ae-2024: {house: assembly, counted_on: 2024-11-23, delimitation: mh_2008, constituencies: 288, publisher: district,
              names: [Assembly2024, ac2024, "2024-11"]}
    # … ge-2009 to ae-2019
  languages: [mar, eng]          # the Forms' scripts, for the text step
  profile: mahform20-1           # the document profile (src/data/profiles/)
```

**The codes `mh`, `ka`, `gj`, `tg`** (`mah`, `kar`, `guj`, `tel` until December 27) are used for the repositories, folders, keys and the site's pages. The old ones stay here, on purpose:

| Where | Names | Why |
|---|---|---|
| `states.yml`: `profile`, `portal`, `doc_type`, `id_prefix` | `karform20-1`, `karform20`, `kar_form20`, `KARF20_`; `guj…`, `tel…`; Maharashtra's `mahform20-1`, `mahform20` (its `mh_form20` and `MHF20_` were always so) | part of the flow's settings and stamps: a change runs every Form again |
| the OCR service's image workspaces | `mah-form20-build_doc_`, `kar-…`, `guj-…`, `tel-…` (set in `read.sh` and `mh_unread.sh`) | the images and open batches are there under these names |
| the downloads | `from_folder` in the infos: `karform20/data/…` | where each file came from, as it was |
| ec-stats | `mah`, `kar`, `guj`, `tel` (`checks.STATES`) | that repository's own codes, for every state |
| the site | `states/kar.html` … | a page that sends the reader to the new address |

## E6. The make targets

From `template.mahdept` §G4, the names kept so a person types the same in every collection. Everything is driven by
`import/pdfs.txt`.

| Target | What it does |
|---|---|
| `make install` | refuses without `.env`; `uv sync` (the code `uv.lock` pins) |
| `make dev` | the local checkouts of the code over the pinned code; `make install` undoes it |
| `make crawl` | the manifests read, what is new registered (urlinfos), the listing pages kept |
| `make download` | the missing sources from the publishers, each checked (it opens, it has a page) before it is kept |
| `make list_all` `KIND=` `SINCE=` `ELECTION=` | the state's index from the dataset, its hfinfos from the index, then `import/pdfs.txt` (`ecform20 list`): every Form on the dataset of `SINCE` (2014) and after; `KIND=digital\|scan\|scan+ocr\|mixed` by the pdfinfos; `DOWNLOADED=1` the sources downloaded here instead |
| `make pull_hf` | (`PDFS_FROM=<folder>`: the listed PDFs a folder has, linked first when their SHA-1 agrees) from the dataset into `LFS/`, only what `pdfs.txt` needs: the state's infos, files lists and indexes; each listed PDF by range requests when they are under half of its zip's bytes, else the whole zip; the tasks' GovDoc files of those elections; every paid answer of the state |
| `make import` | from `LFS/` into `import/` (the listed PDFs, checked against the index's SHA-1; unique by content: a second name of bytes already listed commented out of `pdfs.txt` and named in `import/src/duplicates.txt`) and into `export/<task>/` (the tasks' earlier GovDoc files and paid answers, a file already there kept); each task's profile |
| `make flow` `JOBS=` `STOP_BY=` | each task's `docflow run`, in `JOBS` runs side by side (`ecform20.jobs`, one process each), stopped at `STOP_BY`; paid requests only listed (`DOCFLOW_DEFER`), the Forms wait |
| `make ocr` `ELECTION=` `PAY=1` `WAIT=` | the waiting Forms' strips sent to IndicOCR by batch (`docflow run --batches`); without `PAY=1` the count and price, nothing sent; waits up to `WAIT` (default 8h, through every round, §E7.4) |
| `make export` | each task's `docflow export`: its GovDoc files moved to `export/<task>/` and linked; the status records; the issues |
| `make csv` `ELECTION=` `FORCE=1` | the votes as CSV files, `csv/` (§E7.10); an election made again only when a GovDoc file of it is newer |
| `make push_hf` | refuses while an `output/` holds a GovDoc file of its own, and for a trial; `ecform20 push`: `import/pdfs/` and `export/` into `LFS/` (the sources and the GovDoc files a zip an election, made again when one of its files changed; each paid answer once, into its month's zip), the files lists and indexes from the zips; then uploaded a folder a commit (sources, infos, crawl, GovDoc files, answers), each index with its zips; then the hfinfos from the index. Must succeed before `git commit` |
| `make publish` | `push_hf`, then archive.org, then the Wayback Machine (mahform20_old §F4.5) |
| `make clean_images` | after a commit: `flow/*/batches/` (the strip images sent to IndicOCR) and the task's workspace on the OCR workspace API (`docflow batch --delete`); refused while a batch is open or a Form waits |
| `make validate`, `issues`, `report` | `docflow validate`; every issue a row; the arithmetic by election (`review/f20_rows.md`) |
| `make sample`, `review` | review lists for Studio; Studio on a task's files |
| `make check` | no GovDoc file left unexported; the samples (`docflow expect`), when there are any |
| `make check_import`, `status` | the import part's check of its infos (report in `import/logs/`); the README's status table |
| `make explain` | `docflow explain`: what `make flow` would run, per step |

* **The runs:** the first, `make crawl download list_all import flow`, then `make ocr` (the price), `make ocr PAY=1`,
  `make export push_hf`, `git commit`, `make clean_images`. **A fresh clone:** `make list_all pull_hf import`, then
  `docflow explain`: nothing to run, nothing to pay.
* **Rules,** as `template.mahdept`'s: push only what was pulled; an election is pushed only when it was pulled whole;
  a trial never pushes (`state.yml`'s `kind: trial`).
* `mahform20_old` named `list_all` `make sources` (`KIND=`, `SINCE=`, `SAMPLES=`), kept there by the person's
  decision; a new repository takes the template's names.

## E7. The pipeline: `build_doc_`, as built in `mahform20_old` and run on every Form of 2014 to 2024

### E7.1 The flow

| Step | Task | Tool kind | Does |
|---|---|---|---|
| `import` | `import_manifest` | import | the PDFs linked in `input/pdfs/`; `source.record` from the urlinfos |
| `text` | `pdf_words` (`ocr: none`, `languages` the state's) | extractor | the text layer (unipdf); a page with none left without words (`core:text_left`) |
| `layer_kind` | `text_layer_kind` | classifier | `text_layer: good / bad` on each page |
| `lines` | `ruled_lines` (`vertical_strategy`, `horizontal_strategy: lines`) | line builder | lines that stop at the table's rules |
| `page_kind` | `f20_page_kind` | classifier | `votes`, `summary`, `cover`, `repeat`, `blank`, `unread` on each page, from its words (the arithmetic's first version) |
| `layout` | `pdftable_finder` | block builder | the table blocks; a table over pages one block |
| `tables` | `pdftable_cells` (`header_rows: auto`, `data_rows: true`) | table builder | the cells |
| `table_check` | `ruled_table_check` (`serials: true`) | checker | docflow's checks |
| `scan_split` | `f20_scan_tables` | splitter | the scanned pages read in strips by IndicOCR (§E7.3), then the file's one document (`doc_type`, `id_prefix`) |
| `check` | `f20_check` (version 3) | checker | the arithmetic (§E7.5) |

* **Born-digital pages** go `text` to `table_check`, free. **Scanned pages** (`text_layer: bad`, no words) are read by
  `scan_split`, paid.
* **`scan_split` is a splitter** because of docflow's rules (GovDoc §8.1, docflow §P4): an extractor may not come after
  a line builder, and before a builder docflow sets its whole layer aside (a table builder's: every block's cells, a
  partly scanned Form's text pages' too); before a splitter, only the documents. So it takes `one_document`'s place,
  writes `pages`, `lines`, `blocks`, `tables`, `documents` and `issues`, reads only the pages tagged `bad` that have
  no words and those a picture covers (§E7.3), and on a run again takes off its own earlier words, lines, blocks and issues first (docflow leaves a
  step's lines and words in place when it runs again).
* **`check` is last:** a checker applies where the step before it applies, and `scan_split` applies to every file.

### E7.2 Why strips (the trials of December 12, `mahform20_old/flow/build_doc_/logs/lines/`, `logs/strips/`)

* **A whole page** sent to IndicOCR was cut off at its answer's length (half a table's rows lost), and five of seven
  pages went sideways; docflow's `page_ocr` put IndicOCR's words on Tesseract's boxes at 33 s a page. A page cut into
  strips of rows, the page's whole width: 144 strips of 52 pages, 2 cut off; 1,764 of 1,847 station rows added up.
* **IndicOCR's columns, not the column rules:** on bent pages the rules matched IndicOCR's columns in 3 to 9 strips of
  26 to 29, and a strip cut at the table the rules gave lost the serial columns.
* **No Tesseract** for the first reading, for boxes or for the way up.

### E7.3 `f20_scan_tables` (`ecform20/scan.py`, `scangrid.py`; version 6)

1. **The page rendered at 200 dpi,** grey.
2. **Which way up** (`scangrid.orient`), from the table's rules alone: data cells are wider than tall whichever way the
   page was scanned (upright or on its side), and the header's tall rows are above the data rows (right way up or
   upside down; `header above`, `header below`, `header unclear`). Right first on 114 of 120 pages the serials
   confirmed.
3. **The tilt** from the rules longer than a third of the page, taken out when over 0.15°.
4. **The rows:** the horizontal rules followed across the table in 8 stripes and linked (a bent photograph's rows are
   found); the table's box from where the rules run (its height the reach of the long column rules); the data rows the
   longest run of gaps the usual height (0.7 to 1.45 of it), carried up and down over gaps up to 2.5 rows high (a rule
   too faint to follow; the totals under the stations).
5. **Strips** of at most 15 rows (a gap holding two rows counts as two), the page's whole width, their top and bottom at
   their rules' highest and lowest points, 4 pixels to spare. Not sent: a last strip of one gap two rows or more high,
   or with no figures between its rules (the table's foot to the scan's edge, which IndicOCR refuses). A strip under
   160 pixels high is sent with white under it (IndicOCR's recognizer refuses thinner, HTTP 400).
6. **Each strip to IndicOCR** (`indic`, `table_format: html`, `max_tokens: 6144`, at 200 dpi), through docflow's
   deferral: every strip's request is made before the step waits, so a batch takes the page whole. A strip cut off is
   asked again in two halves, both in the same round.
7. **The answer's rows:** the HTML's table rows (a cell spanning columns followed by empty cells, so columns stay in
   place); a row read at the foot of one strip and the head of the next (the same serials, or the same last four cells,
   one of them 10 or more) kept once, the fuller; a row more than twice the page's usual width, or with 8 same cells
   not 0, a loop (`f20:scan_loop`), cut back; in a row a cell short, a cell holding two numbers (`3211 321`,
   `329.329`) split.
8. **Read turned round** when the page's quality (the share of its rows that add up, or of its serials that go up by
   one, the better) is under `flip_below` (0.3), or under `flip_unclear` (0.9) where the header did not say which
   way up; the better reading kept.
9. **The header, once a Form** (`header: true`): the first page read, above its data rows, the page's whole width,
   one more strip: the title and constituency as paragraph blocks, the table's header (the candidates) as a table
   block of header cells, before the page's data block.
10. **Into the file:** a word a token, its box the cell's (the rules where IndicOCR's rows and cells match them one for
    one, else spread evenly over the strip or the table: `approximate`), taken back through the tilt and the turn onto
    the page as printed, clipped to the page; a line a cell; a table block a page, in page order; the page's `run` this
    run's. Then the file's one document, every block in flow.
11. **Issues:** `f20:scan_no_rows` (no table of rules: blank, a signature page), `f20:scan_loop`, `f20:scan_cut` (a
    strip cut off even in halves), `f20:scan_text_dropped` (a scanner's text taken off a page, below).
12. **A scan with a scanner's text** (December 26; before, `f20:scan_skipped` or left unread): a page is a scan when
    pictures cover 0.6 of it or more (`pictured`), whatever text it has. Text drawn invisible the text step leaves
    unread, and tags the page `text_layer: good` all the same: read here too. Text drawn over or under the picture is
    dropped, with the lines, table blocks and issues made from it, and the picture read. The version stays 6: only
    such pages read otherwise than before, and those read before are named and run again (`--force scan_split`):
    West Bengal's 12 and Maharashtra's 178 Forms of 2014 and later (§E17).
13. **A word as GovDoc keeps text:** IndicOCR writes ड़ as one character, NFC as two; each word is normalized first (34
    Forms of Madhya Pradesh had failed on it).
14. **A strip IndicOCR refuses** each time it is sent (HTTP 400; 12 strips of 9 of Madhya Pradesh's Forms) is named by
    its key in the task's `refused.txt`: read as having no rows and not sent again. Its stations show as missing in the
    checks. Committed with the task.

### E7.4 Batches and rounds

* **Paid only when asked:** `make flow` lists every strip (`DOCFLOW_DEFER`) and the Form waits; `make ocr PAY=1`
  sends them (`docflow run --batches --pay indic`). A batch holds at most 5,000 strips.
* **The cost is an estimate, not Modal's bill:** docflow writes about $0.0004 a strip and $0.05 a batch (a GPU start) into `batches.json`, and `spent.sh`, `--status` and
  `BUDGET` add those up. What was really charged is on modal.com.
* **The budget** (`BUDGET=60 scripts/run/finish.sh`) counts batches sent since December 26. One command may send at most $15, or what is left if less; without `BUDGET`, $15 a command and no total.
  Eight states run at once and each reads what is left for itself, so the total can go over.
* **Going on after a stop:** answers are kept, open batches are collected by the next run, and `done/` in each list's folder says which states are finished.
  A state is tried six times, 3 minutes apart. A strip refused each of three times goes into `refused.txt` (§E7.3, 14).
* **When Modal is disabled** (`workspace … is disabled`, docflow's exit 5) `read.sh` writes `plan/modal_disabled`; no state sends after that and `finish.sh` stops. The next
  `finish.sh` removes the file and tries again, so look at Modal's billing first. This was added after the run that met it (§E18) and has not been met since.
* **Rounds:** a round's requests depend on the answers before it (a strip cut off: its halves; a page read badly: the
  other way up; the header: once the first page is settled), so a Form can take 4 to 5 rounds. `docflow run --batches`
  goes round by itself while `--batch-wait` lasts (counted from the command's start), so `make ocr` waits 8 hours by
  default, one unattended command.
* **Never paid twice:** an answer is kept under its request (the strip's image), in `responses/`, so a run again, a
  later version of the step or a pull on a fresh clone sends nothing already sent. A change to how the strips are cut
  (`scangrid.py`) makes new images: frozen once a state's run starts. **On one machine:** another machine's libraries
  (pdfium, OpenCV, zlib) give other PNG bytes for the same pixels, so the OCR of a state runs on one machine.
* **Several states at once on one machine:** `DOCFLOW_WORKSPACE` names a run's image workspace; a repository not in git
  would otherwise share one with its neighbours.
* **Maharashtra's run** (December 12 to 14): $8.43 in 23 batches through the flow, about $0.19 in trials outside it;
  13,871 strips in the first round, then 1,559, 420, 377, 84, 74 and 15 in small batches.

### E7.5 `f20_check` and the arithmetic (`ecform20/tasks.py`, `arith.py`)

A row with at least 4 numbers is a **station row** when its first or second cell is a number (or a station's number
with a letter, `76(A)`) and no word says it is a total, else a **total row**; it **adds up** when a run of its numbers,
from one of its first six cells, sums to the number after it. The rules' versions:

| Version | Adds |
|---|---|
| 1 | the table bake-off's rules (`mahform20_old/poc/compare_tables/`); `f20_page_kind` keeps them |
| 2 | a row whose first cells say it sums others ("Progressive upto round 2", "Grand total", "Cumulative") is a total; a run from any of the first six cells; a station with no votes, or votes for one candidate, adds up |
| 3 | an empty cell after a row's first number is 0 (Forms that print a zero blank) |
| 4 | proposed (§E10): the run may sum to any of the next three numbers (Forms that print total votes before the valid votes) |

`f20_check` (version 3) reads every table block's body rows in order as one table (header cells and repeated headers
left out) and raises:

| Code | Severity | When |
|---|---|---|
| `f20:row_sum` | error | a station row that does not add up |
| `f20:column_sum` | error | a run of total rows where, in a column (lined up from the right), no row has the sum of the stations since the last totals, of the stations on its page, or of all the Form's stations, alone or with the totals rows above it in the run |
| `f20:no_vote_table` | error | no table block with a station row |
| `f20:pages_out_of_order` | info | 2 pages or more out of the longest rising run of the pages' middle serials (pages of 5 stations or more; not when the first column is not the serial): a scan made back to front |
| `f20:rows_checked` | info | always, one a file: the counts, for `make report` |

**What it found in Maharashtra** (December 14, every Form of 2014 to 2024): 18,179 of 477,726 station rows (3.8%) do
not add up; born-digital 1.6%, scanned 7.1% (Lok Sabha 2024's scans 11.3%, most of them phone photographs). 30 Forms
have pages out of order.

### E7.6 A footer over the table (`ecform20/lines.py`; version 1)

The Forms the Election Commission's Encore system makes (mPDF) print a large "Page 3" at the foot of the page, over the
vote table's last rows, so its words fall in the table's cells: "1 279" for 279 votes. A state with `footer_over_table: true`
in `states.yml` has `f20_lines` for its `lines` step: docflow's `ruled_lines`, the footer's words (the word "Page" and
the page's own number after it, both 1.25 times the page's median word height or more) left out, then put on a line of
their own, which `pdftable_finder` takes out of the table (`furniture_patterns: ['^Page \d+$']`). Where the table has few candidates its text is
nearly the footer's size (Kerala, Assam, Gujarat, Haryana, Delhi, Manipur, Meghalaya: 7,200 of 10,743 pages), and size does
not tell them apart: `footer_over_table: at_foot` also takes the two words, of one size and on one line, that end in the last
6% of the page (`at_foot: 0.94`; every one of these Forms' footers ends at 95.6%). A state without the
setting has the flow it had: nothing of Maharashtra's runs again.

**A serial run into the station's number:** where the station's number has a letter and fills its column, the text layer
gives the serial and it as one word, "162161A" (28 rows of Karnataka's Lok Sabha 2024): the row has no serial, and
`f20_check` takes it for a total. `number_gap: 0.06` in `states.yml` is `pdf_words`' own setting: a number set apart from the
rest of its word by that share of the word's height is a word of its own (these gaps are 0.12 or more).

**"Page 3 of 12", and words printed twice** (Odisha, Andhra Pradesh, Karnataka, Punjab): `footer_over_table: of_total` takes, besides
the large "Page 3", the footer's four words, beside one another on one row, at any height and of any size. The same setting takes a word once that is printed twice at one
spot (its box within a quarter of its height of the first's: some 23,000 words of Odisha's and Andhra Pradesh's Forms, 2,500 of Karnataka's, 2,000 of Punjab's, whose cells read "4", "4"): the
second is in no line, and stays among the page's words.

### E7.7 The rules of a printed web page (`rules` in `states.yml`)

Bihar's Lok Sabha 2019 Forms are web pages printed to PDF: white boxes drawn between their double rules cut the rules, and from
page 2 on a whole page came out as one cell. `rules` adds settings to the three table steps: `white_fills: ignore`, and `snap_tolerance: 1`
for the Forms printed so small that two rows were snapped into one. The Forms whose right-hand columns are cut off by the
paper's edge (candidates past the 20th, the totals) stay as they are: the PDF has no more.

### E7.8 Three checks of a Form (`ecform20/checks.py`; `python -m ecform20.checks`)

Made from the GovDoc files, no PDF read again, for the elections of 2014 and later (`SINCE`; the person's decision, December 23), for
the site (`site.openboothdata`, `make checks`):

| Check | Passes when |
|---|---|
| `rows` | in each station's row the candidates add up to the printed valid votes |
| `totals` | each candidate's stations add up to the Form's own printed total (the machine votes, before the postal ones) |
| `official` | each candidate's stations add up to the Election Commission's machine votes in that constituency (`orgpedia/ec-stats`, `export/elections/`) |

Each is `pass`, `fail`, or `cannot` with why (no total column, no table, votes by round of counting…); a failure has its likeliest
`cause` (a misread number, columns shifted, stations missing, another constituency's file…). Written to the task's
`review/f20_checks.tsv`, a line a Form, and `f20_checks.jsonl`, the failures' rows and candidates. The codes and causes are in the
module's docstring. In 2014 Telangana's constituencies are under Andhra Pradesh in ec-stats.

**On the site** (`site.openboothdata`, its own repository, GitHub Pages from `docs/` on `main`): `make checks` runs the checks for each state where a GovDoc file or `checks.py`
is newer than `f20_checks.tsv`. `src/build.py` then gives each state's page a Checks table, and each election with a failure a page of its own, `docs/checks/<state>-ls-<year>.html`
or `-ae-<year>.html`: the constituencies that fail, the likely cause, the rows and candidates that do not fit. `make preview` builds it to look at; `make publish` builds,
commits and pushes. `make update` also runs `make acs`, which uses each state's own environment, and only `mh-form20` has one: use `make checks` and `make publish`.

### E7.9 Lok Sabha 2014, booth by booth (`ecform20/booths.py`; `python -m ecform20.booths`)

Every candidate's votes at every station read, with the station's place on the map: `stations/<state>.csv.gz`, `votes/<state>.csv.gz`, and
`summary.tsv`, a line a constituency: `pass`; `near`, within 1% of the official votes; `fail`; `cannot`.

* **Votes** from the GovDoc files; Jharkhand's web pages and Jammu and Kashmir's spreadsheets; Uttar Pradesh from Raphael Susewind's
  `uploksabha2014.csv` (independents together). A file of a whole seat, or a whole state, is cut where the serials start
  again, and a piece taken as a constituency only when its votes are within 1% of one's official votes. A constituency
  given twice (its own scan, and in its seat's file) keeps the better reading.
* **Places** from Susewind's `mapping-indias-elections`, joined by constituency and booth number. Where the text step left a Form's number
  column out (Uttarakhand: names in an old Hindi font), the number is taken from the PDF's own lines.
* **State on December 24:** 754,186 stations in 25 states, 639,731 of them verified (pass or near), 612,669 of those placed. The results are in `ec-form20/ls2014/`, in no repository.
  (927,553, given here before as the total, is not in these files.)
* **Not published:** the places are CC BY-NC-SA 4.0 and Uttar Pradesh's votes ODbL, the site CC BY 4.0. A person's decision, before any of it
  goes on the dataset or the site.

### E7.10 The votes as CSV files (`ecform20/csvs.py`; `make csv`)

The person's decision, December 26: the data also as CSV, served from GitHub. Each state's repository has its own, `csv/`, in git (one writer a
state, §E1); read by anyone at `https://raw.githubusercontent.com/orgpedia/<state>-form20/main/csv/…` once the repository is public.

| File | A line |
|---|---|
| `csv/index.csv` | an election: constituencies, stations, how many `pass`, `near`, `fail`, `cannot` |
| `csv/<election>/summary.csv` | a constituency: stations, `check` and why, our votes and the official ones, the source's URL |
| `csv/<election>/<state>.<election>.<unit>.csv` | a polling station: its number, as printed, its page; a column a candidate, `NAME (PARTY)`; `valid_votes`, `adds_up`, `check` |
| `csv/<election>/<state>.<election>.votes.csv.gz` | a station and candidate: the whole election in one file |

* **Every Form read is written, right or wrong, and says which:** `check` is the constituency's against the Election Commission's machine votes (`near`: within 1%),
  `adds_up` the station's own arithmetic. A candidate's name and party are the Commission's where the votes tell which one a column is, else as printed.
* **From 2014 on,** with the reading of `checks.py` and the cutting of whole seats and states into constituencies of `booths.py`. Jharkhand's and Jammu and
  Kashmir's Lok Sabha 2014 from their web pages and spreadsheets. Not here: places on the map and Uttar Pradesh's 2014, for their licences (§E7.9).
* **Not in them yet:** NOTA where it is printed after the total, rejected and tendered votes, the postal votes. A Form still waiting for OCR is left out.
* **The README's table:** `ecform20 csv` also writes, between the marks `csv:start` and `csv:end` of the repository's `README.md`, a line an election: constituencies, stations, how many are verified (pass or near).
* **A failing constituency is published, marked,** so that it can be found and fixed: `check` is on each of its lines, the cause in `summary.csv`.
* **Size:** some 360 MB in 30 states on December 27; five files over 5 MB, all Tamil Nadu's `votes.csv.gz`. A file is written only when it changes.

## E8. Large files and Modal

* **What goes where** (the person's decision, December 26):

| | On GitHub | On the dataset (`Orgpedia/ec-form20`) |
|---|---|---|
| `template.ec-form20` | the code, this spec, `states.yml` | nothing |
| each `<state>-form20` | the settings, manifests, infos, status records, `batches.json`, review files, the CSV files | the source PDFs, the GovDoc files, IndicOCR's paid answers, a copy of the infos |
| neither | `.env`, `import/`'s sources and `export/` (they go as the dataset's zips), logs, caches, strip images; the booth places and results of §E7.9 | the same |

* **All of `LFS/ec-form20/` goes to the dataset,** a folder at a time (`make push_hf`; the infos from `import/infos/`, of which `LFS/` has a copy). `LFS/` itself is never in git. Every state together: about 25 GB on December 27.
* **Only what is read:** an election's zips hold the Forms read so far and grow with the next push. A source no flow has taken in (no status record) stays in `import/`, and
  `push` says how many (`make push_hf ALL=1`: packed too); what is in a zip already stays. The lists of polling stations of every state but Maharashtra are held back by this
  rule. A Form waiting for OCR has its source in the zips, its status record in git, and stays out of the GovDoc files' (`pack_govdocs`).
* **Ready for check-in** (`ecform20 layout`): the template's files put in (the repository's own left), no machine's path in a GovDoc file or a status record, a link in `input/`
  to each source, and the waiting Forms' links in `output/`, which would lead to files the dataset lacks, kept out of git by the task's `.gitignore`. A Form leaves that list by
  itself once it is read.

* **The release, in this order:** `make export` (GovDoc files to `export/`, links left), `make push_hf` (into `LFS/`
  and up), `make csv`, `git commit`. git never names a file the dataset lacks.
* **IndicOCR's images and answers go through the Modal Volume:** docflow's batch code puts the images into the
  `ocr-workspaces` Volume in blocks of 500, one commit each; `ecform20/volume.py`, loaded with the tasks, has docflow
  read a batch's `output.jsonl` and `errors.jsonl` from the Volume (`/<workspace>/batches/<batch id>/`) instead of
  through the OCR workspace API, the API's way the fallback (`ECFORM20_VOLUME_READ=0` turns it off).
* **The Modal login** is the machine's `~/.modal.toml` profile of the workspace the OCR workspace API runs in
  (`orgpedia-foundation`). A `.env` must not carry another workspace's `MODAL_TOKEN_ID` / `MODAL_TOKEN_SECRET`: in
  `mahform20_old` it did, and the upload went to that workspace's Volume while the API read its own
  (`missing_files`).
* **After a run is committed,** `make clean_images` deletes the batch images (Maharashtra's: 5.9 GB) and the Modal
  workspace; every answer is in `responses/`.

## E9. Duplicates and odd files

* **Every file in `import/` is unique by content:** `make import` leaves out a second name of bytes already listed and
  names it in its report (Maharashtra: 10 duplicate PDFs).
* **A file that is not one Form** (several constituencies in one file; a second file for one constituency; an earlier
  version) is keyed by a person's decision in `record_keys.yml` (§E4).

## E10. Open

1. **The scan step's details into the file** (the FYI of `mahform20_old/SPEC.md` §F6.2a): each scanned page's turn
   and tilt into `page.orientation` and `page.skew` (`writes` gains them), so Studio and every reader turn the page as
   the step did; the rest (why, the grid, quality, the strips, the answers' keys, the header's answer) into the run's
   `params` or an info issue a page, once it is found where `ctx.note` goes (it is in none of the file, the status
   record or the run log). Then the answers can be zipped by election (§E3).
2. **The totals rows under the last station** are not read on some scans (the strips stop at the last ruled data row:
   Assembly 2014, 101, page 2): taken in by the scan step's next version.
3. **The check's fourth version and `f20:no_row_totals`:** the run may sum to any of the next three numbers (Lok Sabha
   2014, 166 and 159: 245 and 233 failing rows to 0; all of Maharashtra 3.7% to 2.8%); a Form whose rows have no total
   (Lok Sabha 2014, 78: a `Tot` row a page and a `Com`, cumulative; Lok Sabha 2024, 262: the column cut off in the
   scan) reported once when 80% or more of its rows fail even so, and checked through its totals rows instead. On such
   a Form some rows add up by chance: the row check alone can be fooled.
4. **ECI's totals** (done as a check, from ec-stats, §E7.8; the fixing of single cells still open): each candidate's EVM votes in each Assembly segment (ECI's "Details of Assembly Segment of PC";
   for Assembly elections, the results by constituency) check every column of a Form exactly, find rows missing or
   read twice, and fix a single misread cell for certain (its row and its column off by the same number); how they
   come in (as sources read into GovDoc files, or otherwise) is to be decided.
5. **Reading again** the rows still failing, cheapest first: Tesseract inside the scan step (a cell at a time between
   its row's rules, the rules taken out; cut from the file's boxes it fixed 1 row of 1,200, the boxes being too rough),
   IndicOCR again on the row, a stronger model; a second reading taken only when the row then adds up and it differs
   from IndicOCR's in one or two cells.
6. **Every reading kept:** in the call cache always; in the file, one shown reading with IndicOCR's text in the changed
   words' `original_text` and an info issue a row reread with every tier's reading (C), whole-table candidates a page
   where a tier disagrees on a page's rows or columns (A, GovDoc §8.8); annotations a row (B) not chosen. The person
   to decide.
7. **Fewer rounds for the next states:** a strip's rows sized by the text it will hold (a page of 45 columns gets fewer
   rows a strip than one of 15), so answers are seldom cut off; the way up settled before sending (Tesseract reading
   which way a few serial cells' digits run); the header in the first round.
8. **Pages with a scanner's text:** done December 26 (§E7.3, 12).
9. **The steps of the plan not built** (`mahform20_old/SPEC.md` §F6.2: roles, names, constituency links, metadata; the
   repairs task, the JSON results, the tables), in this template when a second state needs them.

10. **Text PDFs whose numbers are in a font not read** (`core:text_unread` on a page no picture covers): Rajasthan's Lok
   Sabha 2014 (20 Forms), Uttar Pradesh's 2024 (2), a few of Maharashtra's. To be read by OCR, or the font's table made.
11. **The first row after a page break** dropped or run into the row before (22 of Karnataka's Forms, nearly all Assembly 2018).
12. **Files under the wrong constituency:** `ka.ge-2019.ac207` has 216's votes, `ka.ge-2014.ac67` 74's, `ka.ge-2014.ac8` 10's: to be
   renamed by a person (`record_keys.yml`).
13. **Tables not found:** Forms read with `f20:no_vote_table` that are text PDFs: Kerala's Lok Sabha 2014 and 2019 by the row check's
   rules (253 Forms; `checks.py` reads them), Manipur's (120), a few elsewhere.

## E11. Moving `mahform20_old` into `mah-form20` (now `mh-form20`)

Done but for step 5, the first push. Kept as it was planned, with the code of that time, `mah`.

1. **The template:** this spec; `copier.yml`, `states.yml` (Maharashtra's from `mahform20_old`'s `elections.yml` and
   `settings.yml`, with the codes of §E4); `template/`; `packages/ecform20/` with `mahform20_old`'s
   `src/mahform20/` (the tasks, `arith`, `scangrid`, `scan`, `volume`, `jobs`, `files`, `sources`, `sample`,
   `report`) and `import/src/mahform20_import/`, made for any state (the state, its elections, its keys from
   `state.yml`); the sync code (`hf_zip`, `check_lfs`, `push`, `pull`, `sync`, `import`) after `mahdept`'s `sync.py`
   and `pull.py`, for elections in place of months; the tests (`mahform20_old`'s 26 and the import part's), passing.
2. **`mah-form20`** made by copier; Maharashtra's own files copied in: the manifests, `constituencies/`,
   `record_keys.yml`, the profile, `conf/`, the review lists, the samples, a `SPEC.md` of what Maharashtra decides
   (`mahform20_old/SPEC.md` §F2, §F4.5–§F4.7, §F5, the notes on its Forms).
3. **The data, by a script run once** (`ecform20 migrate --from ../mahform20_old`; `mahform20_old` left as it is): each PDF to `import/pdfs/mah/<election>/` under
   its new key (`2024-06/mah.ls2024.ac216.form20.pdf` → `mah/ge-2024/mah.ge-2024.ac216.form20.pdf`); the infos
   rewritten with the new keys, elections and paths; the GovDoc files and status records renamed to the new keys;
   `export/build_doc_/responses/` (17,916 answers) and `batches.json` copied as they are (the same keys: nothing paid
   again). Not moved: `batches/`, `cache/`, the Modal workspace (deleted once the move is checked).
4. **No step run that need not be:** file ids are content hashes and do not change, but the source's name and path in
   each GovDoc file do. On a copy first, `docflow explain`: if it says the steps after `import` run again, either they
   run (free: every answer from the cache, on the Mac that made them; about 3 hours) or the stamps are carried over as
   `template.mahdept`'s `make restamp` does; decided from what `explain` says. Then `make report`: 3.8% of station rows
   not adding up, as before.
5. **The first push:** the dataset `Orgpedia/ec-form20` made by the person (with a write token in `.env`), its card;
   `make export push_hf`, `git commit`; then a fresh clone, `make list_all pull_hf import`, `docflow explain`: nothing
   to run, nothing to pay. `Orgpedia/mahform20`, never written, set aside by the person.

## E12. Steps

1. This spec (December 19). 2. The template's skeleton and the shared code, its tests passing (§E11 1; done
December 19, §E15). 3. `mh-form20`
made and the data moved, on a copy first (§E11 2–4). 4. The first push and the fresh clone (§E11 5). 5. The open items
of §E10, in the order the person chooses. 6. A second state from the template.

## E13. Where this differs from import.md, docflow and `template.mahdept`

| There | Here |
|---|---|
| a partition is a month (`<YYYY-MM>`, import.md §I2) | an election (`ge-2024`): every Form of an election in one zip (§E3, §E4) |
| the infos a file a kind and year (`infos/<kind>/<YYYY>.jsonl`, import.md §I3) | a file a kind and election, beside the sources (`infos/<state>/<form>/<election>/<kind>.jsonl`; the person's decision, December 20) |
| a domain is the publisher's group (import.md §I2a) | a state; one repository a state, all writing one dataset (§E1) |
| docflow's `page_ocr` reads a scanned page whole, its words on Tesseract's boxes (docflow §T5) | `f20_scan_tables` reads a page in strips of rows, no Tesseract, its words' boxes the cells' (§E7.3) |
| one step a kind's work (GovDoc §8.1) | `f20_scan_tables`, a splitter, writes a scanned page's words, lines, table blocks and the file's document (§E7.1) |
| docflow reads a batch's answers through the OCR workspace API | `volume.py` swaps docflow's private `batch._lines` for a reader from the Modal Volume, the API's the fallback; the doc repository is not changed (§E8) |
| `template.mahdept`'s paid answers by month, its GovDoc files by month | the answers by month for now (by election later, §E10 1), the GovDoc files by election |

## E14. Decisions

#### 0.12 (December 27): the spec checked against the code and the folders
No decision of the person's, and no code changed. Added: §E0, §E18, §E19, the table of old codes (§E5a), the budget and Modal's stop (§E7.4), the site's check pages (§E7.8), the README's table (§E7.10).

#### 0.11 (December 27): four codes made two letters; every state laid out
The person's decision, after a review of Maharashtra's layout: `mah`, `kar`, `guj` and `tel` are `mh`, `ka`, `gj` and `tg` everywhere a code stands: the repository, the
folders in `import/`, `LFS/` and on the dataset, and the keys (`mh.ge-2014.ac210.form20`). Nothing had been published under the old ones.
**Kept:** the document profile (`mahform20-1`), the portal (`mahform20`), `doc_type` and `id_prefix` of each, as the flow's settings are part of its stamps and a change
would run every Form again; the downloads' folders (`data_ec_form20/karform20`); ec-stats' own codes (`checks.STATES`); the OCR service's names of the image workspaces.
**No folder of a person's machine in what is published:** a GovDoc file's `source.url` is `file:///<state>-form20/import/…`, not `/Users/…`.
**A status record for every PDF read stays in git; a constituency that fails the check is in the CSV files, marked,** so it can be found and fixed. The repositories
are made on GitHub, public, when the push is asked for; only for states with Forms read.

#### 0.10 (December 26): the flow for every state with Forms; hidden text; the checks
Sixteen more states with `flow: true` (Chhattisgarh, Daman and Diu, Goa, Jharkhand, Jammu and Kashmir, Lakshadweep, Madhya Pradesh, Mizoram,
Puducherry, Rajasthan, Sikkim, Telangana, Tripura, Uttarakhand, Uttar Pradesh, West Bengal), all with `footer_over_table: of_total` and `number_gap`,
their flows as run since December 23. `ge-2014` added to Bihar, Andhra Pradesh and Delhi, downloaded December 24 from the publishers' sites.
The person's decisions: the checks, and the work, for 2014 and later only; every text PDF first; of the scans, for the budget, every Lok
Sabha one and then the Assemblies after 2020, the others later; the work checked in to git and to the dataset as it is read (§E8); the votes as CSV files in git (§E7.10).

#### 0.9 (December 23): Odisha, Andhra Pradesh, Karnataka, Punjab, Bihar read again
After the first run: `footer_over_table: of_total` for Odisha, Andhra Pradesh, Karnataka (was `true`) and Punjab (§E7.6), `rules` for Bihar (§E7.7). The other states'
flows and stamps are as they were.

#### 0.8 (December 23): twelve more states, their elections with text PDFs
The person's decision: the elections whose Forms are text PDFs run next. Of the Encore system: Kerala (ae-2021, ae-2026,
ge-2024), Assam (ge-2024, ae-2026), Gujarat (ae-2022), Meghalaya (ae-2023, ge-2024), Manipur (ae-2022, ge-2024), Haryana (ae-2024), Delhi
(ae-2020), with `footer_over_table: at_foot` (§E7.6). In layouts of their own: Karnataka (ge-2009, ge-2014, ge-2019), Punjab (ae-2012,
ge-2009, ge-2014, ge-2024), Odisha (ge-2009, ge-2014, ge-2019, ae-2014, ae-2019), Bihar (ge-2019), Tamil Nadu (ae-2011), Andhra
Pradesh (ae-2004, ae-2009). Each with a profile of its own. Their `counted_on` and `record_date` are not set yet: a person's (import.md §I4).

#### 0.7 (December 22): Karnataka's flow; the footer over the table
Karnataka the second state with the flow, its Lok Sabha 2024 first (224 Forms, every page born-digital): `flow: true`, its
profile `karform20-1` (Maharashtra's, with its own doc_type), `footer_over_table: true` (§E7.6). The person's one-time
exception to import.md §I4's "`record_date` is set once": the 224 Forms' `record_date`, 2024-01-01 since the
downloads were laid out with no counting day known (§E16), made the counting day, 2024-06-04; nothing was published yet.

#### 0.6 (December 20): every state's downloads taken as far as import/ (§E16)
The person's decisions: the template moves to `~/orgpedia/ec-form20/template.ec-form20`, every state's repository
beside it (`ec-form20/<code>-form20`), each taken only as far as `import/` (no flow but Maharashtra's); by-elections
`ab-YYYY` (Assembly) and `gb-YYYY` (Lok Sabha); the lists of polling stations by their own list (`rev-<date>`,
`ae-2026`, `ge-2024`); a unit `pc<n>` when only the parliamentary constituency is known, else a serial `p1, p2…`
for a person to rename in `record_keys.yml`; the files cloned on the Mac (APFS, no disk used); a source's top folder
its file's kind (`pdfs`, `xls`, `xlsx`, `csv`, `html`).

#### 0.5 (December 20): the lists of polling stations of Assembly 2024 laid out
The person's decision: the domain is `pslists` (a key's last part stays `pslist`, one list a key:
`mh.ae-2024.ac210.pslist.en.xlsx`); the lists are Assembly 2024's. The 287 English lists `download_ps` saved
(December 20) laid out by `ecform20 take_pslists` (`make take_pslists FROM=… ELECTION=ae-2024`):
`import/xlsx/mh/pslists/ae-2024/` (the person's decision: a domain's sources under their files' kind, `xlsx/`, not
`pdfs/`; on the dataset `xlsx/mh/pslists/ae-2024.zip`), their urlinfos and downloadinfos (each list's station count in it), and
`import/config/pslists/manifests/ae-2024.csv` (the portal's district and constituency codes; a list's `source_url`
the page with them after `#`, the page having no address a list). 213-Hadapsar: the portal gave no list ("A data
source instance has not been supplied for the data source 'PSDataSet'"), registered with its downloadinfo
`failed`. No Marathi lists yet.

#### 0.4 (December 20): two domains below the state, form20 and pslists
The person's decision: a state repository holds two domains, the Form 20s and the lists of polling stations, the
state above the form in every top folder (`import/pdfs/<state>/<form>/<election>/`, `import/infos/<state>/<form>/…`,
`flow/<form>/<task>/`, `export/<form>/<task>/`, and on the dataset `pdfs/<state>/<form>/<election>.zip`,
`govdocs/<state>/<form>/<task>/…`), as `cabsec2` keeps its domains; one dataset, `Orgpedia/ec-form20`; the
lists' sources in `pdfs/` beside the Forms'; a form's own config in `import/config/<form>/`; keys
`<state>.<election>.<unit>.<form>`. The lists kept as Excel, English and Marathi. `ecform20 relayout` moves a
repository made before (mh-form20) once; nothing runs again.

#### 0.3 (December 20): the infos beside the sources
The person's decision: the infos laid out as the sources are, `import/infos/<state>/<election>/<kind>.jsonl` (and on
the dataset `infos/<state>/<election>/<kind>.jsonl`), not a file a kind and year: two elections of one year (Lok
Sabha and Assembly 2009) are two files. No step of the flow reads the infos, so nothing runs again.

#### 0.2 (December 19): the template and its code built (§E15)
The template, `states.yml` and the `ecform20` package as §E15 says; the spec made to match: the GovDoc files named
`<key>.pdf.govdoc.json.zst` (docflow's names, unchanged); `import/downloads.txt` for the sources still to download, so
`import/pdfs.txt` is only the list to work on; the profile written by `make import` from the package; `make check`
for the samples and `make check_import` for the import part's infos.

#### 0.1 (December 19): the first draft
The person's decisions of December 18 and 19. **One dataset for every state's Form 20s,** `Orgpedia/ec-form20`, a
repository a state (`mh-form20`, `ka-form20`, …), made from one template, `template.ec-form20`, as the Maharashtra
departments are from `template.mahdept`; `mahform20` renamed `mahform20_old`, its work moved into `mh-form20`. **The
large files out of git:** sources, GovDoc files and paid answers on the dataset, `LFS/ec-form20/` their local copy,
git the small things. **A zip an election** for the sources and the GovDoc files, with a files list and an index
(range requests); **the paid answers by the month paid for now, by election later.** **Elections** `ge-YYYY` (Lok
Sabha) and `ae-YYYY` (Assembly); **keys** `<state>.<election>.<unit>.form20` (`mh.ge-2024.ac210.form20`), changed
now, while nothing is on the dataset or archive.org. **The pipeline** as built in `mahform20_old` (§E7), its code in
the template's package.

## E15. As built (December 19)

**The template** (`copier.yml`, `states.yml`, `template/`): copier asks only the state's code and renders its entry
of `states.yml` into `state.yml` (code, name, kind, dataset, profile, doc_type, id_prefix, languages, elections),
`import/config/settings.yml` (once: the publisher's clients and user agent, the tries, the pauses, archive.org and
the Wayback Machine as in `mahform20_old`), `flow/form20/build_doc_/src/flow.yml` (`mahform20_old`'s, with the state's
profile, portal, languages, doc_type and id_prefix), the makefiles (§E6), `pyproject.toml` (the code pinned by
tag: `doc_tag`, `template_tag`), `.gitignore`, `env.example`, the READMEs and a `SPEC.md` of the state's own.
Maharashtra's entry keeps `mahform20_old`'s profile (`mahform20-1`), doc_type (`mh_form20`), id prefix (`MHF20_`)
and portal (`mahform20`), so its steps' settings do not change in the move.

**The package** `packages/ecform20/`, command `ecform20`:

| Module | What |
|---|---|
| `state.py` | the repository's top (`state.yml`), its elections, keys (`<state>.<election>.<unit>.form20`), paths; the old codes and keys turned into the new (`ls2024` → `ge-2024`, for §E11) |
| `imp/` | `mahform20_old`'s import part: elections and keys from `state.yml`, paths by state and election, `import/downloads.txt`, the hfinfos from the state's index, archive.org's fields named by the state, a file taken out of its election's zip when not here |
| `tasks.py`, `arith.py`, `scangrid.py`, `scan.py`, `volume.py` | the Form 20 tasks as run in `mahform20_old`, unchanged but for their module's name (`f20_scan_tables` version 6, `f20_check` version 3; `ECFORM20_VOLUME_READ=0`, or the old name, turns the Volume read off) |
| `dataset.py`, `push.py`, `pull.py`, `importer.py`, `listing.py` | the zips an election (stored, names sorted, times fixed), the files lists and indexes (docflow's `write_index`), the answers a month; `push`, `pull` (range requests or whole zips, `PDFS_FROM`), `import` (unique by content), `list` |
| `jobs.py`, `files.py`, `report.py`, `sample.py`, `profiles/` | the run helpers, the root found from `state.yml`; the document profile |

**Checked:** 45 tests (the arithmetic, the strips, the import part's rules, the keys and elections, the zips' bytes,
push, pull with the dataset faked, import with a duplicate). A Maharashtra repository rendered by copier, two
born-digital Forms of Assembly 2019 run through `make flow` (the same pages, words, blocks, document ids and issues
as `mahform20_old`'s files), exported and packed (`ecform20 push`: one election zip each for the sources and the
GovDoc files, the index's byte ranges right); a git clone of it with only `LFS/` given, `ecform20 import`, `docflow
input` and `docflow explain`: 2 files, nothing to run. Nothing was uploaded, nothing paid.

**The move, tried on a copy** (December 19; `ecform20 migrate --from ../mahform20_old`, §E11 3): 2,141 sources,
12 infos files (2,297 sources' urlinfos), 8 manifests renamed by election, record_keys.yml, 1,683 Forms (status
record and GovDoc file renamed, no old key left in either), the review lists and batches.json, 17,916 paid answers
(packed: one zip, `2026-12.zip`, 17.8 MB), import/pdfs.txt (the old flow's 1,708 Forms). On a sample of 30 Forms
of the six elections of 2014 to 2024, half of them scans: `docflow explain` gave every step but `check` "stamp
matches", and `check` to run only for its version (2 to 3, waiting in mahform20_old too); run, nothing paid
(no request listed), then nothing to run; the 30 GovDoc files valid. The whole `docflow input` (hashing 5.3 GB of
PDFs) runs on the Mac, not in the trial.

**Not built yet, on December 19** (the move has been made since; the rest is still open): the move on `mh-form20` itself (§E11 3, the commands in §E11); the first push (§E11 5, needs the dataset and a
write token); `make update_from_copier` tried on a real update; a tag (`v0.1.0`) for `template_tag`, and doc's
`perf-saves` released under a tag for `doc_tag` (until then a state runs with `make dev`).

## E16. Every state, as far as import/ (December 20)

**Where:** the template `~/orgpedia/ec-form20/template.ec-form20`; a repository a state beside it,
`ec-form20/<code>-form20` (35: the states and union territories of the downloads; Maharashtra's is `mh-form20`, a
link to `~/orgpedia/mh-form20`). `states.yml` has every state's entry (written by `scripts/states_from_downloads.py`
from the downloads; Maharashtra's by hand): its name, its elections as the downloads have them, `flow: false` then; 30 of the 35 have `flow: true` now, all but Andaman and Nicobar, Arunachal Pradesh, Chandigarh, Himachal Pradesh and Nagaland. copier
makes a repository with `flow: false` without `flow/` (`_exclude`), its makefile's flow targets saying so.

**The downloads:** `~/orgpedia/data_ec_form20/<code>form20/data/`, made by one downloader for every state:
`manifest.csv` and `form20/<election>/<year>/` (the Form 20s), `polling_stations/<list>/<when>/` (each published
list: `AC001_<name>.csv` a constituency, `pdf/` the published PDFs, `source.txt` its title, page and the day read,
`manifest.csv` the PDFs' URLs; the combined `polling_stations.csv` made from the others). Taken in by
`ecform20 take_downloads --from <data> [--files clone|copy|link|none] [--hash]` (`make take_downloads FROM=…`), a
run again changing nothing but what changed:

| Downloads | import/ |
|---|---|
| `form20/assembly/2021/AC001_X.pdf` (manifest row: `ac_no` 1) | `pdfs/tn/form20/ae-2021/tn.ae-2021.ac1.form20.pdf` |
| `form20/assembly_bye/2019/…` (only `pc_no` 4) | `pdfs/tn/form20/ab-2019/tn.ab-2019.pc4.form20.pdf` |
| a row with neither | `…/<part>/<state>.<part>.p<n>.form20.<ext>`, in `config/form20/record_keys.yml` (`by_url`) with the site's words |
| a second file of one unit | `…<unit>-2…`, in `record_keys.yml` too |
| `form20/assembly/2014/AC002.xls` (`jk`: xls; `jh` 2014: Excel saved as HTML) | `xls/jk/form20/ae-2014/…`, `html/jh/form20/ge-2014/…` (the kind from the file's first bytes) |
| `polling_stations/revision/2024-10-29/AC001_X.csv`, `pdf/AC001_X.pdf` | `csv/tn/pslists/rev-2024-10-29/tn.rev-2024-10-29.ac1.pslist.csv`, `pdfs/tn/pslists/…/….pdf`: one key, two files |
| `polling_stations/revision/2027_draft/`, `/current/`, `assembly/2026/`, `counts/2009-2027/` | `rev-2027-draft`, `rev-current`, `ae-2026`, `counts-2009-2027` |
| a list's file not named by constituency (`D01_District.pdf`) | `….p<n>.pslist.pdf`, in `config/pslists/record_keys.yml` (`named`) |

* **infos:** `import/infos/<state>/<form>/<part>/urlinfos.jsonl, downloadinfos.jsonl`: the manifest's fields (the
  URL, its page, the constituency, the site's words), `record_date` the election's counting day when set in
  `states.yml`, else the first day of its year, a list's date, or the day it was read; downloadinfos `success` with
  the file's time, size, kind, the folder it came from (and its SHA-1 with `--hash`), or `failed` with the site's
  error for a file listed but not given. A list's key has `files`: each of its files, a CSV `made_from: pdf` (the
  downloader read it from the list's PDF) or `page` (the site's table as served, there being no file).
* **config:** `import/config/<form>/manifests/<part>.csv`: the downloader's rows, each with its key.
* **Left out:** what is not a Form 20 (Gujarat's turnout and statistical reports), the lists' combined CSVs,
  unfinished downloads (`.part`); counted in the run's report. A key of an earlier run that no download gives now (one
  renamed in `record_keys.yml`) is listed in `import/logs/take_downloads_stale.txt`, for a person to remove.
* **Done December 20, without the files:** every state's repository made and `take_downloads --files none` run (the
  infos, manifests, keys): 21,524 Form 20s and 1,147 the sites listed but did not give, 274 Form 20s with a serial, 61
  lists of polling stations in 7,727 files (650 with a serial: Uttar Pradesh's 518 district PDFs).
* **The files, all of them, December 28** (the person's decision: `data_ec_form20/` is an old folder, to be retired once all its data is known to be elsewhere):
  `scripts/take_all_downloads.sh`, each file cloned and its SHA-1 taken. Before, only what the flow had read was here. Checked by SHA-1: every Form 20 and every list of polling
  stations in `data_ec_form20/` is in a state's `import/`. What `take_downloads` leaves out (the downloader's programs, its lists and logs, each list's `source.txt`, the combined CSVs,
  unfinished files, Gujarat's turnout and statistical reports) is in `<state>-form20/import/src/downloads/`, and what was at the folder's top (`status/`, `make_status.py`) in
  `text_run/downloads_top/`; neither goes to git or the dataset. **Until a push these are the only other copies.** Nothing here reads `data_ec_form20/` any more
  (Jharkhand's web pages and Jammu and Kashmir's spreadsheets of 2014 are read from `import/html/` and `import/xls/`).

### E16a. New data for one state: fetch, then add (the person's decision, December 28)

Two steps, so that a person sees what was fetched before anything is read.

1. **Fetch**, once a link: `import/fetch/<name>/`, with `fetch.py` (this link's program: each election office's site is its own), `manifest.csv` (a line a file: its election, constituency, address) and `files/` (not in
   git). `make fetch NAME=<name>` runs it, and again without fetching twice. `ecform20.imp.fetching` has what every such program needs. Files that came by hand need only the manifest. The state's
   `import/fetch/README.md` says it for a reader.
2. **Add:** `make add FROM=import/fetch/<name>` (`ecform20/add.py`): the new files cloned into `import/` under their keys, measured, the text PDFs read, the scans' strips counted and priced, the GovDoc files exported, the
   CSVs made for these elections, the three checks; what became of each file in `added.tsv`. **OCR is paid only with `PAY=1`**, at most `MAX_COST` dollars (8).

**What is there is not changed.** The same address with the same bytes, or the same constituency with the same bytes, is the same source. The same address with other bytes is reported and left for a person. A constituency's
second file is `<unit>-2`. A file whose bytes are another constituency's is taken in and marked `same file`, not read twice. The whole manifest is looked at before the first file is taken.

Both use `text_run/`'s environment until a state's own can be made (§E18). An election not in `states.yml` works; it is to be added there for its counting day. The site's pages are made by the site's own
`make acs checks preview`.

**Beside the rest of the template** (checked in the code, December 28). `import/fetch/<name>/` is the state's own: a template update writes only `import/fetch/README.md`, and the check-in commits `fetch.py`,
`manifest.csv` and `added.tsv`, not `files/`. Two clashes were found and closed: `take_downloads`, run again, keeps the lines `make add` put in the manifests and `record_keys.yml`; and `make add` stops if a `docflow run`
is going on, or the state is being checked in, since they write the same `import/pdfs.txt`. An election before 2014 gets its CSVs only when named, as `make add` does; the official figures it is checked with begin in 2014.

**The first real use** (December 28): Andhra Pradesh's Lok Sabha 2024, `ap-form20/import/fetch/ge-2024/`. The page has 25 PDFs, one a parliamentary constituency with its seven Assembly segments: all fetched and taken in (1,983 pages). Pages in most of them are scans, so all 25 wait for OCR: 3,884 strips, about $1.60. Nothing was sent, and there is no CSV yet. Whether the segments come apart as they did in Tripura's Lok Sabha 2019 is seen after OCR.
The site's certificate is signed under Let's Encrypt's new root, which `certifi` here does not have: the downloader now also knows the root's link to the old one (`imp/lib/more_certificates.pem`). Sites are always verified.

## E17. The runs of December 23 to 26

**Where:** `~/orgpedia/ec-form20/text_run/`, a folder beside the states' repositories and in none of them: a snapshot of the code
(`code/`), its environment, and the scripts that run every state's flow with it, a Form added to those a repository has. The
changes made there for speed (a GovDoc file kept in memory through its steps and written once, `DOCFLOW_SAVES=once`; fonts read only when used) are
docflow's and unipdf's: on a branch `form20-speed` of each since December 28, pushed, for the person to merge (docflow's on `perf-saves`; unipdf's on v0.2.2). A state's `pyproject.toml` still pins v0.7.21, whose task
versions and results are the same.

The scripts are in this repository since December 28 (`run.sh` is `scripts/run/text.sh`, `ls2014.sh` is `scripts/run/read.sh`, `layout.sh` is `scripts/checkin.sh lay`); `rest2014.sh`, finished, was left out.

| Script, as named then | What it ran |
|---|---|
| `run.sh` | every text PDF, all years: 9,467 Forms (December 23) |
| `ls2014.sh` | Lok Sabha 2014, text and scans; the engine of the two below (`LISTS=`, `TEXT_FIRST=1`, `STATES=8`) |
| `rest2014.sh` | the last 379 text PDFs of 2014 and later (December 24) |
| `finish.sh` | the scans, in the person's order: Lok Sabha 2014, 2019, 2024 and its by-elections, then the Assemblies of 2026 back to 2021; `BUDGET=` dollars stops the sending. The lists are in `plan/`; `mh_unread.sh` does Maharashtra's part |
| `layout.sh` | every state laid out for check-in (December 27): the four renamed (`layout.py`), the makefiles and settings from the template, then `checkin.sh lay`: `export`, `LFS/`, `csv/`, the README's tables. Nothing committed or sent |
| `checkin.sh` | `status`: a line a state, read here, on the dataset, on GitHub; `code`: this repository, and the branches above; `data`: each state's `make pdfinfo export report push_hf csv`, then its commit and push. Beside a run: a state being read is left for the next time |

**The order** (the person's decisions, §E14, 0.10): elections of 2014 and later; every text PDF first, free; then the scans, every Lok Sabha one (2014, 2019, 2024, by-elections: `plan/01` to `04`)
before the Assemblies, 2026 back to 2021 (`plan/11` to `16`); the rest later (`plan/later.tsv`). `run.sh` came before the limit to 2014, so older text PDFs are read too.

**The plan of December 26** (what is done of it: §E18). The dollars are the script's estimates:

| | Forms | Pages | About |
|---|---:|---:|---:|
| Lok Sabha, 2014 on (102 of Maharashtra's among them) | 2,265 | 36,247 | $50 |
| Assemblies 2021 to 2026 (19 of Maharashtra's among them) | 2,062 | 25,860 | $36 |
| Left for later (`plan/later.tsv`): Assemblies 2014 to 2020, Assembly by-elections | 1,801 | 22,362 | $31 |

For Lok Sabha 2014 IndicOCR came to about $7.65 (5,533 pages), before this plan.

Maharashtra's 57 Assembly Forms of 2014 and 2019 with a scanner's text (760 pages) wait too.

**No source** for Lok Sabha 2014: §E18.

## E18. Where it stands, and what is known to be wrong (December 28)

| | Forms |
|---|---:|
| Downloaded, all years (all in the states' `import/` since December 28) | 24,153 |
| Listed by the sites but not given | 1,302 |
| Taken in by the flow, a status record each | 18,633 |
| – read (`done`) | 17,333 |
| – `waiting` for OCR | 1,294 (25,794 pages) |
| – `failed` | 6 |

**The votes, 2014 on** (`csv/index.csv` of the 30 states): 11,557 constituencies and 2,723,568 stations; 8,479 constituencies `pass`, 977 `near`, 1,333 `fail`, 768 `cannot`;
2,320,914 stations verified. New on December 28: Jammu and Kashmir's Lok Sabha 2014, 71 constituencies and 7,817 stations (66 `pass`, 5 `near`), left out before because `xlrd` was not installed. **On GitHub:** this repository, public since December 28, and the site as of December 22; and the repositories of Kerala and Andhra Pradesh, the first of the states' (below). **On the dataset:** Kerala's (153 MB) and Andhra Pradesh's (about 1.7 GB).

**The scans** stopped on the night of December 26 to 27, when Modal disabled the OCR's workspace:

| Plan | Scans | Read | Not read |
|---|---:|---:|---:|
| Lok Sabha 2014 | 189 | 179 | 10, the same bytes as others |
| Lok Sabha 2019 | 799 | 702 | 96 (Andhra Pradesh, Telangana, West Bengal), and 1 the same bytes as another |
| Lok Sabha 2024 | 1,156 | 2 | 1,154 |
| Lok Sabha by-elections | 19 | 0 | 19 |
| Assemblies 2026 to 2021 | 2,043 | 11 | 2,032: these lists not started |

The scripts' estimate: $17.71 since December 26, $33.89 in all. Two batches are open (West Bengal, 6,309 strips; Telangana, 393). Modal is off until December 31. To go on then: `BUDGET=… scripts/run/finish.sh`; the lists in `plan/` were made again on December 28 and hold only what is not read.

**Every state is packaged** (`scripts/checkin.sh lay`, December 28): the 17,339 GovDoc files that are read (or failed) are in the zips, the 1,294 waiting Forms are in git as `waiting` and nowhere else.
Put right that day: machines' paths in the status records and in 398 GovDoc files; links to files the dataset would lack; `layout.py`'s cloning (gone); old codes in the scripts and
the README.

**Still to do before anyone else can install a state's repository:**

1. **The tag `v0.1.0`** that a state's `pyproject.toml` pins does not exist, so `make install` and `uv.lock` cannot be made. It is given once `doc_tag` is raised. `doc_tag` (`v0.7.21`) lacks the speed changes:
   to be raised once `form20-speed` is merged and tagged.
2. **`f20_scan_tables` changed on December 26** (a scanner's hidden text, §E7.3) and its version did not; the Forms concerned were run again by hand. `versions.lock` records the code as it is now. Maharashtra's Forms
   with such text (`plan/mh-ls.tsv`, `mh-ae.tsv`) are still to be read again.

**Known problems of the data:**

* **Rows lost at page breaks:** the first row after one is dropped or run into the row before (§E10, 11: 22 of Karnataka's Forms). In the CSV files, 125 constituencies `fail` and 31 are `near` with the cause `rows_missed`; not all are page breaks.
* **Files under the wrong constituency** (`other_constituency`): 13. `ka.ge-2014.ac8` and `ac67`, `ka.ge-2019.ac207`, `gj.ge-2019.ac116`, `kl.ae-2021.ac66`; and eight second files of Rajasthan's Lok Sabha 2014 (`ac17-2` to `ac20-2`). For a person to rename.
* **One file given for several constituencies:** at least 47 listed PDFs are the same bytes as another and are read once. Most of Maharashtra's Lok Sabha 2024 `ac11` to `ac21` and ten of Andhra Pradesh's Lok Sabha 2014 are among them: the right files are to be found.
* **Fonts not read** (`core:text_unread`): §E10, 10. The code is also on pages read by OCR since, so its count (881 Forms) is not the number left.
* **Tables not found** (`f20:no_vote_table`): 1,356 Forms, 492 of them Kerala's, 358 Manipur's, 289 Maharashtra's. `checks.py` reads some of these all the same (§E10, 13).
* **Failed:** six of Maharashtra's, with `unknown block`: `ae-2014.ac169`, `ae-2024.ac105`, `ac129`, `ac277`, `ge-2019.ac265`, `ge-2024.ac156`.
* **PDFs that will not open:** 35 of the 21,351 downloaded (tried with PDFium): Madhya Pradesh's Assembly 2018 (28) and 2023 (3), Punjab's Lok Sabha 2019 (`ac54` to `ac56`), Odisha's Lok Sabha 2004 (`ac135`). To be downloaded again.
* **No file here:** Himachal Pradesh and Nagaland, any election. Lok Sabha 2014: also Andaman and Nicobar, Arunachal Pradesh, Chandigarh, Lakshadweep, Tripura, West Bengal, and Uttar Pradesh (its votes in §E7.9 are Susewind's).
  Lok Sabha 2019: also Andaman and Nicobar, Arunachal Pradesh, Delhi, Lakshadweep, Uttar Pradesh. Lok Sabha 2024: also Andaman and Nicobar, Jharkhand, Jammu and Kashmir.

**The site** (`site.openboothdata`, December 28): the checks are made for all 30 states and a preview is in `_preview/` (not in git); the site is published after the states' repositories it links to, when the person says so.
**Its mark for polling-station lists** (the person's decision): a diamond in an election's box, filled when the list published for that very election is parsed, hollow when it is here and not parsed yet. A list of a nearby date gives no mark: it is on the state's page under its own date, and the reader decides if it is close. Today 3 are filled (Assam 2026, Maharashtra's Assembly 2024, Tamil Nadu's Lok Sabha 2024) and 5 hollow.
 `checks.py`, `csvs.py` and
`booths.py` read the Forms through `checks.each`, a new pool every 400 files: `max_tasks_per_child` stopped for good on Maharashtra's 1,682.

**New data goes in by two steps**, §E16a: tried on December 28 on a copy of Goa, its Assembly 2017 taken out and fetched again from a local page: the 40 Forms gave the same CSVs
(1,642 stations, 1,564 verified), and three scans of 2022 stopped at the price. `PAY=1` is not tried: Modal is off until December 31. `make register`, `crawl` and `download` still work on Maharashtra's lists
alone (the others have the downloader's columns).

**Tests:** the package's 98 pass (December 28), with `text_run`'s copy of docflow. On the branches `form20-speed`: govdoc 154, docflow 654, unipdf 455; Studio's were not run.

## E19. What lives outside this repository

Decided by the person on December 28. The repositories are then: `<state>-form20`, one a state; `template.ec-form20`; `site.openboothdata`; and `ec-stats`, a separate one, used to verify.

| What | Where | Decided, and done |
|---|---|---|
| The run scripts, `checkin.sh`, `layout.sh`, `layout.py` | was `text_run/` | **moved:** `scripts/run/`, `scripts/checkin.sh`, `ecform20 layout` (without the renaming, which is done) |
| The lists of what to read | `text_run/plan/`, `todo.tsv` | **a program makes them:** `scripts/run/lists.sh` (`ecform20 unread`). Against the lists of December 26 it gives the same Forms still to read, but for those with the same bytes as another |
| The speed changes to docflow and unipdf | branches `form20-speed` of `orgpedia/doc` and `mukundesh/unipdf` | **pushed;** the person merges them. Then a tag, `doc_tag` raised, and `text_run/code/` dropped |
| The site | `site.openboothdata/` | **stays** its own repository; its changes are committed there |
| Progress and logs: `plan/`, `done/`, `lists/`, `checkin/`, the environment | `text_run/` | **stays out**, never in git |
| Lok Sabha 2014 by booth | `ec-form20/ls2014/` | **stays out**, for its licences (§E7.9) |
| Lok Sabha 2014 of Andhra Pradesh, Bihar and Delhi: 488 PDFs | was `text_run/newdata/`, links into `maheci/` | **in the state repositories**, every one (checked by SHA-1); the downloader's lists in `import/src/newdata/` |
| `data_ec_form20/` | `~/orgpedia/` | **to be retired:** all its data is in the state repositories (§E16); the folder is not deleted yet |
| `maheci/`, `raphael-data/`; `uploksabha2014.csv`, not found in `~/orgpedia` | `~/orgpedia/` | **stay** |
| Credentials: `mh-form20/.env`, `~/.modal.toml` | | **stay out**, always |
| Left over: `_before_rename/`, `review/`, `_placeholders_aside/`, `text_run/_to_delete/`, `text_run/rendered/` | `ec-form20/` | **deleted**, after a check that nothing in them was the only copy |
| An old copy of this repository, files of December 19 and 20, no commits | `~/orgpedia/template.ec-form20/` | not decided |

**The state repositories will be public** (the person, December 28), all 35, the five with no Form read among them: `checkin.sh` commits their records and code alone. Tried with `checkin.sh try` on copies of seven states. This repository is public too, since a state's repository installs from it; `ec-stats` stays private.

**Before each commit** the files to be committed are searched for keys, tokens and passwords; the old commits of the 14 state folders that had any, and of this repository, were searched on December 28: none.

**Done on December 28:** this repository public; Kerala checked in whole (977 Forms, 712 CSV files), then compared from outside: a fresh clone is the same commit, and the 75 files on the dataset have the same content as here. Then Andhra Pradesh (911 Forms read, 305 CSV files).
**The PDFs of Forms waiting for OCR go to the dataset too** (§E8): Andhra Pradesh's 66, the 25 of Lok Sabha 2024 among them, are there; their GovDoc files follow once they are read.

**Next, in this order:** (1) Andhra Pradesh's Lok Sabha 2024 read by OCR, when Modal is back; (2) docflow's and unipdf's branches merged by the person and tagged, `doc_tag` raised, this repository tagged `v0.1.0`, and a fresh clone of a state installed (§E6); (3) the other
states and the site, each when the person says so. OCR goes on when Modal is back (from December 31).
