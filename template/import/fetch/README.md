# New files, fetched

One folder a link, made once: `import/fetch/<name>/`, for example `2026-assembly/`.

| File | What | In git |
|---|---|---|
| `fetch.py` | the program that finds this link's files and fetches them | yes |
| `manifest.csv` | a line a file: where it came from, and what it is of | yes |
| `files/` | the files themselves | no (`make add` puts them in `import/`; the dataset has them) |
| `added.tsv` | what became of each file, written by `make add` | yes |

**1. Fetch:** `make fetch NAME=<name>`. It can be run again: a file already here is not fetched again.

**2. Add:** `make add FROM=import/fetch/<name>`. It links the new files into `import/`, reads the text PDFs (free), makes the
CSV files and runs the checks. For scans it stops at their count and price; the same command with `PAY=1` sends them to OCR.

## manifest.csv

`election, form, ac_no, ac_name, pc_no, pc_name, url, source_page, link_text, counted_on, path, error`

* `election` and `path` are needed. `election` is `ge-2024` (Lok Sabha), `ae-2026` (Assembly), `ab-2025` or `gb-2025` (their
  by-elections); `path` starts at the manifest's folder.
* `form` is empty for a Form 20, `pslist` for a list of polling stations (`election` is then the election it was published for,
  or `rev-2026-10-29` for a revision of the rolls). A list is taken in, not read.
* `ac_no` is the assembly constituency's number. With neither it nor `pc_no`, the file gets a serial (`p1`, `p2`…).

Files that came by hand or by mail need no program: put them in `files/`, and write their lines in `manifest.csv`.

## fetch.py

Each election office builds its site its own way, so each link has its own short program. `ecform20.imp.fetching` does the
rest: pauses between requests, checks that a PDF is a PDF, names the files and keeps the list.

```python
from ecform20.imp.fetching import Fetch

f = Fetch(__file__)
page = "https://ceo.example.gov.in/form20-2026"
for url, text in f.links(page, r"\.pdf$"):          # the page's links to PDFs, with their words
    n = text.split("-")[0]                          # "12-Name": constituency 12
    f.get(url, election="ae-2026", ac_no=n, ac_name=text, source_page=page)
f.done()
```
