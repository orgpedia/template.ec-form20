"""A state's repository: its top, its settings (state.yml), its elections and its keys (the template's spec §E4, §E5a).

Every path and key of the code is made here, so no other module joins a state, an election or a key by hand.

  record key   <state>.<election>.<unit>.<form>           mah.ge-2024.ac210.form20, mah.ae-2024.ac210.pslist
  form         the domain below the state: form20 (the Form 20s), pslists (the lists of polling stations; a key's
               last part pslist, one list a key)
  election     ge-<YYYY> (Lok Sabha), ae-<YYYY> (Assembly), be-<YYYY> (a by-election), mc-<body>-<YYYY> (municipal)
  the source   import/<kind>/<state>/<form>/<election>/<key>.<ext>; on the dataset <kind>/<state>/<form>/<election>.zip,
               the kind its files' (pdfs for form20, xlsx for pslists)
  a task       flow/<form>/<task>/, its large files export/<form>/<task>/
"""

from __future__ import annotations

import os
import re
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

import yaml

DATASET = "Orgpedia/ec-form20"
STATE_RE = re.compile(r"^[a-z]{2,3}$")
# A partition: an election, or for the lists of polling stations the list itself (the person's decisions, December
# 20): ge- (Lok Sabha), ae- (Assembly), ab- (an Assembly by-election), gb- (a Lok Sabha by-election), be- (a
# by-election, Maharashtra's), each with its year or `unknown`; mc-<body>-YYYY (municipal); rev-<the list's date or
# name> (a revision of the rolls: rev-2024-10-29, rev-2025-01-10-final, rev-current); counts-<years>.
PART = r"(?:(?:ge|ae|be|ab|gb)-(?:\d{4}|unknown)|mc-[a-z0-9]+-\d{4}|rev-[a-z0-9][a-z0-9-]*|counts-[a-z0-9][a-z0-9-]*)"
ELECTION_RE = re.compile(rf"^{PART}$")
HOUSES = ("assembly", "lok_sabha", "municipal")
HOUSE_OF = {"ge": "lok_sabha", "gb": "lok_sabha", "ae": "assembly", "ab": "assembly", "be": "assembly",
            "mc": "municipal"}
PUBLISHERS = ("ceo", "district", "sec", "provided")
FORMS = ("form20", "pslists")  # the domains below the state (the template's spec §E3)
DOMAIN_OF = {"form20": "form20", "pslist": "pslists"}  # a key's last part → its domain
# a source's top folder is its file's kind (the person's decision, December 20): pdfs/, xlsx/, xls/, csv/, html/
KIND_OF_EXT = {"pdf": "pdfs", "xlsx": "xlsx", "xls": "xls", "csv": "csv", "html": "html", "htm": "html"}
KINDS = ("pdfs", "xlsx", "xls", "csv", "html")


def kind_of(ext_or_name: str) -> str:
  """'pdf' → 'pdfs', 'en.xlsx' → 'xlsx', 'mah.ae-2024.ac1.form20.pdf' → 'pdfs'."""
  ext = ext_or_name.rsplit(".", 1)[-1].lower()
  return KIND_OF_EXT.get(ext, ext)
# <state>.<election>.<unit>.<form>; the unit ac<n>, ac<n>-<m>, ac<n>-2, ac<n>-v1, w<n>, w<n><letter>
KEY_RE = re.compile(rf"^([a-z]{{2,3}})\.({PART})\.([a-z0-9][a-z0-9-]*)\.(form20|pslist)$")
UNIT_RE = re.compile(r"^(\d+)(?:-(\d+))?$")


# ------------------------------------------------------------------------------------------------------------ keys
def unit(ac_no: str) -> str | None:
  """'210' → 'ac210', '081' → 'ac81', '240-243' → 'ac240-243'; None for what is not a constituency ('00', '')."""
  m = UNIT_RE.match((ac_no or "").strip())
  if not m or int(m.group(1)) == 0:
    return None
  first = int(m.group(1))
  return f"ac{first}-{int(m.group(2))}" if m.group(2) else f"ac{first}"


def make_key(state: str, election: str, ac_no: str, form: str = "form20") -> str | None:
  u = unit(ac_no)
  return f"{state}.{election}.{u}.{form}" if u else None


def parse_key(key: str) -> tuple[str, str, str]:
  """(state, election, unit) of a record key; ValueError for anything else."""
  m = KEY_RE.match(key)
  if not m:
    raise ValueError(f"{key!r} is not <state>.<election>.<unit>.<form> (form: {', '.join(FORMS)})")
  return m.group(1), m.group(2), m.group(3)


def form_of(key: str) -> str:
  """The key's domain below the state: form20 (…form20) or pslists (…pslist)."""
  parse_key(key)
  return DOMAIN_OF[key.rsplit(".", 1)[1]]


def state_of(key: str) -> str:
  return parse_key(key)[0]


def election_of(key: str) -> str:
  return parse_key(key)[1]


def constituencies_of(ac_no: str) -> list[int]:
  """'240-243' → [240, 241, 242, 243]; '210' → [210]."""
  m = UNIT_RE.match((ac_no or "").strip())
  if not m:
    return []
  first = int(m.group(1))
  last = int(m.group(2)) if m.group(2) else first
  return list(range(first, last + 1))


def election_year(election: str) -> int:
  """The year in a partition's code (ae-2024 → 2024, rev-2024-10-29 → 2024); 0 when it has none (ab-unknown)."""
  m = re.search(r"\d{4}", election)
  return int(m.group(0)) if m else 0


# The first state's earlier codes (mahform20_old: ls2024, ac2024, mc_pune_2017) and its keys, for the move (§E11)
OLD_ELECTION_RE = re.compile(r"^(ls|ac)(\d{4})$|^mc_([a-z0-9]+)_(\d{4})$")


def new_election(old: str) -> str:
  """'ls2024' → 'ge-2024', 'ac2024' → 'ae-2024', 'mc_pune_2017' → 'mc-pune-2017'; a new code is returned as it is."""
  if ELECTION_RE.match(old):
    return old
  m = OLD_ELECTION_RE.match(old)
  if not m:
    raise ValueError(f"{old!r} is neither an election code nor an old one")
  if m.group(1):
    return f"{'ge' if m.group(1) == 'ls' else 'ae'}-{m.group(2)}"
  return f"mc-{m.group(3)}-{m.group(4)}"


def new_key(old: str) -> str:
  """'mah.ls2024.ac216.form20' → 'mah.ge-2024.ac216.form20'."""
  parts = old.split(".")
  if len(parts) != 4 or parts[3] != "form20":
    raise ValueError(f"{old!r} is not <state>.<election>.<unit>.form20")
  key = ".".join([parts[0], new_election(parts[1]), parts[2], "form20"])
  parse_key(key)
  return key


# ------------------------------------------------------------------------------------------------------- elections
@dataclass(frozen=True)
class Election:
  code: str
  house: str
  body: str
  topic: str                 # the election as archive.org's topic and title say it: "Lok Sabha 2024"
  counted_on: str            # every source's record_date
  delimitation: str
  constituencies: int
  publisher: str
  names: tuple[str, ...] = field(default_factory=tuple)

  @property
  def year(self) -> int:
    return election_year(self.code)

  @property
  def record_date(self) -> str:
    """Every source's record_date: the counting day, else the first day of the year (import.md §I9 3), else ''."""
    return self.counted_on or (f"{self.year}-01-01" if self.year else "")


def load_elections(data: dict, where: str = "state.yml") -> dict[str, Election]:
  out: dict[str, Election] = {}
  for code, entry in (data or {}).items():
    if not ELECTION_RE.match(code):
      raise ValueError(f"{where}: {code!r} is not an election code (ge-YYYY, ae-YYYY, be-YYYY, mc-<body>-YYYY)")
    entry = dict(entry)
    counted_on = str(entry.pop("counted_on", "") or "")  # not known yet for most states' elections: ""
    if counted_on and not re.match(r"^\d{4}-\d{2}-\d{2}$", counted_on):
      raise ValueError(f"{where}: {code}: counted_on {counted_on!r} is not YYYY-MM-DD")
    if counted_on and counted_on[:4] != code[-4:]:
      raise ValueError(f"{where}: {code}: counted on {counted_on}, not in its year")
    entry.setdefault("house", HOUSE_OF.get(code.split("-")[0], "assembly"))
    entry.setdefault("body", "")
    entry.setdefault("topic", code)
    entry.setdefault("delimitation", "")
    entry.setdefault("constituencies", 0)
    entry.setdefault("publisher", "ceo")
    e = Election(code=code, counted_on=counted_on, names=tuple(str(n) for n in entry.pop("names", ()) or ()),
                 **entry)
    if e.house not in HOUSES:
      raise ValueError(f"{where}: {code}: house must be one of {HOUSES}")
    if e.publisher not in PUBLISHERS:
      raise ValueError(f"{where}: {code}: publisher must be one of {PUBLISHERS}")
    out[code] = e
  return out


def by_name(elections: dict[str, Election]) -> dict[str, str]:
  """Every name an election is known by (its code too) → its code. A name on two elections is refused."""
  names: dict[str, str] = {}
  for code, election in elections.items():
    for name in (code, *election.names):
      if names.get(name, code) != code:
        raise ValueError(f"elections: the name {name!r} is on {names[name]} and {code}")
      names[name] = code
  return names


# ----------------------------------------------------------------------------------------------------------- state
@dataclass(frozen=True)
class State:
  root: Path
  code: str
  name: str
  dataset: str
  elections: dict[str, Election]
  profile: str = ""
  doc_type: str = ""
  id_prefix: str = ""
  languages: tuple[str, ...] = ("eng",)
  kind: str = "state"         # state | trial: a trial never pushes

  # -- folders
  @property
  def lfs(self) -> Path:
    """The dataset's local copy, at its paths."""
    return self.root / "LFS" / self.dataset.split("/")[-1]

  @property
  def imported(self) -> Path:
    return self.root / "import"

  @property
  def exported(self) -> Path:
    return self.root / "export"

  def task(self, name: str, form: str = "form20") -> Path:
    """flow/<form>/<task>/."""
    return self.root / "flow" / form / name

  def export_dir(self, name: str, form: str = "form20") -> Path:
    """export/<form>/<task>/: a task's GovDoc files and paid answers, for the dataset."""
    return self.exported / form / name

  # -- a source
  def pdf_rel(self, key: str, ext: str = "pdf") -> str:
    """<kind>/<state>/<form>/<election>/<key>.<ext>, the kind the file's (pdfs, xlsx, csv…), below import/ (and,
    loose, below LFS/ before packing)."""
    return f"{self.sources_rel(form_of(key), kind_of(ext))}/{election_of(key)}/{key}.{ext}"

  def pdf(self, key: str, ext: str = "pdf") -> Path:
    return self.imported / self.pdf_rel(key, ext)

  def member_rel(self, key: str, member: str) -> str:
    """<kind>/<state>/<form>/<election>/<member>: a source by its member's own name (<key>.pdf, <key>.en.xlsx)."""
    return f"{self.sources_rel(form_of(key), kind_of(member))}/{election_of(key)}/{member}"

  def sources_rel(self, form: str = "form20", kind: str = "pdfs") -> str:
    """<kind>/<state>/<form> (pdfs/mah/form20, xlsx/mah/pslists): a domain's sources of one kind, a zip an election,
    with its files list and index."""
    return f"{kind}/{self.code}/{form}"

  def pdf_zip_rel(self, election: str, form: str = "form20", kind: str = "pdfs") -> str:
    return f"{self.sources_rel(form, kind)}/{election}.zip"

  def index_rel(self, form: str = "form20", kind: str = "pdfs") -> str:
    return f"{self.sources_rel(form, kind)}/{self.code}_{form}_index.tsv"

  def files_rel(self, form: str = "form20", kind: str = "pdfs") -> str:
    return f"{self.sources_rel(form, kind)}/{self.code}_{form}_files.txt"

  def govdocs_rel(self, task: str, form: str = "form20") -> str:
    return f"govdocs/{self.code}/{form}/{task}"

  def responses_rel(self, task: str, form: str = "form20") -> str:
    return f"responses/{self.code}/{form}/{task}"


def find_root(start: Path | None = None) -> Path:
  """The repository's top: the nearest folder up from here with a state.yml (ECFORM20_ROOT overrides)."""
  env = os.environ.get("ECFORM20_ROOT")
  if env:
    return Path(env).resolve()
  here = (start or Path.cwd()).resolve()
  for d in (here, *here.parents):
    if (d / "state.yml").is_file():
      return d
  raise SystemExit(f"no state.yml in {here} or above: run from a state's repository (made from template.ec-form20)")


def load_state(root: Path | None = None) -> State:
  root = Path(root) if root else find_root()
  return _load(root.resolve())


@lru_cache(maxsize=8)
def _load(root: Path) -> State:
  path = root / "state.yml"
  data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
  code = data.get("code")
  if not code or not STATE_RE.match(code):
    raise ValueError(f"{path}: code {code!r} is not a state's code (2 or 3 lower case letters)")
  kind = data.get("kind", "state")
  if kind not in ("state", "trial"):
    raise ValueError(f"{path}: kind must be state or trial")
  return State(root=root, code=code, name=data.get("name") or code, dataset=data.get("dataset") or DATASET,
               elections=load_elections(data.get("elections") or {}, str(path)), profile=data.get("profile") or "",
               doc_type=data.get("doc_type") or f"{code}_form20", id_prefix=data.get("id_prefix") or "",
               languages=tuple(data.get("languages") or ("eng",)), kind=kind)


def listed(root: Path) -> list[tuple[str, str, str]]:
  """import/pdfs.txt: (state, election, key) a line, <state>/<form>/<election>/<key>; comments and blank lines left
  out."""
  path = root / "import" / "pdfs.txt"
  out = []
  for n, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1) if path.exists() else []:
    line = line.split("#", 1)[0].strip()
    if not line:
      continue
    parts = line.split("/")
    if len(parts) != 4:
      raise ValueError(f"import/pdfs.txt line {n}: {line!r} is not <state>/<form>/<election>/<key>")
    s, f, e, k = parts
    if parse_key(k)[:2] != (s, e) or form_of(k) != f:
      raise ValueError(f"import/pdfs.txt line {n}: {k} is not of {s}/{f}/{e}")
    out.append((s, e, k))
  return out
