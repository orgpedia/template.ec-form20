"""Every path of the import part, made in one place (import.md §I2, §I2a; the template's spec §E3, §E5).

The state is the first domain, the form (form20, pslists) the second, the election the partition:

  import/<kind>/<state>/<form>/<election>/<key>.<ext> a source, as downloaded or taken out of its zip; the kind its
                                                      files' (pdfs for form20, xlsx for pslists)
  import/infos/<state>/<form>/<election>/<kind>.jsonl the records, a file a kind and election, beside the sources
  import/config/settings.yml, constituencies/         shared by the forms
  import/config/<form>/manifests/, record_keys.yml    a form's own
  import/downloads.txt                                the sources still to download, <state>/<form>/<election>/<key>
  import/pdfs.txt                                     the sources to work on (make list_all), the same lines

The dataset has the same paths below its top, except that each election's sources are one zip,
<kind>/<state>/<form>/<election>.zip. The date arguments stay so the programs read as before; the election comes from
the key.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

from ecform20.state import DATASET, KINDS, election_of, kind_of, load_state

UNKNOWN = "unknown"
ISO_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def partition_year(date: str | None) -> str:
    return date[:4] if date and ISO_DATE_RE.match(date) else UNKNOWN


@dataclass(frozen=True)
class Paths:
    root: Path
    state: str = "mah"
    dataset_name: str = DATASET.split("/")[-1]
    form: str = "form20"

    @classmethod
    def of(cls, root: str | Path, settings=None, form: str = "form20") -> "Paths":
        st = load_state(Path(root))
        return cls(st.root, st.code, st.dataset.split("/")[-1], form)

    @property
    def kind(self) -> str:
        """The usual top folder of the form's sources (pdfs for form20, xlsx for Maharashtra's pslists); a file's
        own is kind_of() its extension."""
        return "pdfs" if self.form == "form20" else "xlsx"

    # -- folders
    @property
    def import_dir(self) -> Path:
        return self.root / "import"

    @property
    def config(self) -> Path:
        """The form's own config (manifests, record_keys.yml); settings.yml and constituencies/ are one level up."""
        return self.import_dir / "config" / self.form

    @property
    def manifests(self) -> Path:
        return self.config / "manifests"

    @property
    def infos(self) -> Path:
        return self.import_dir / "infos"

    @property
    def pdfs(self) -> Path:
        return self.import_dir / self.kind / self.state / self.form

    def all_pdfs(self) -> list[Path]:
        """Every kind's folder of this form's sources: import/<kind>/<state>/<form>/."""
        return [self.import_dir / k / self.state / self.form for k in KINDS]

    @property
    def crawl(self) -> Path:
        return self.import_dir / "crawl" / self.form

    @property
    def logs(self) -> Path:
        return self.import_dir / "logs"

    @property
    def pdfs_txt(self) -> Path:
        """The sources still to download (in mahform20_old, import/pdfs.txt)."""
        return self.import_dir / "downloads.txt"

    @property
    def lfs(self) -> Path:
        return self.root / "LFS" / self.dataset_name

    # -- the parts below pdfs/ and infos/, the same here and on the dataset
    def _domain(self, domain: str | None) -> str:
        if domain and domain != self.state:
            raise ValueError(f"this repository is {self.state}'s: refused {domain!r}")
        return self.state

    def pdf_rel(self, date: str | None, key: str, ext: str = "pdf", domain: str | None = None) -> str:
        return "/".join([kind_of(ext), self._domain(domain), self.form, election_of(key), f"{key}.{ext}"])

    def zip_rel(self, key: str, domain: str | None = None, ext: str = "pdf") -> str:
        """The election's zip on the dataset, which holds <key>.<ext>."""
        return f"{kind_of(ext)}/{self._domain(domain)}/{self.form}/{election_of(key)}.zip"

    def infos_rel(self, kind: str, election: str, domain: str | None = None) -> str:
        return "/".join(["infos", self._domain(domain), self.form, election, f"{kind}.jsonl"])

    # -- here
    def pdf(self, date: str | None, key: str, ext: str = "pdf", domain: str | None = None) -> Path:
        return self.import_dir / self.pdf_rel(date, key, ext, domain)

    def infos_file(self, kind: str, election: str, domain: str | None = None) -> Path:
        return self.import_dir / self.infos_rel(kind, election, domain)

    def infos_glob(self, kind: str) -> str:
        return f"{self.state}/{self.form}/*/{kind}.jsonl"

    # -- the dataset's local copy (LFS/<dataset>/), at the dataset's paths
    def lfs_pdf(self, date: str | None, key: str, ext: str = "pdf", domain: str | None = None) -> Path:
        """A loose copy in LFS/ (pull_hf's range requests write them so); else the member of lfs_zip()."""
        return self.lfs / self.pdf_rel(date, key, ext, domain)

    def lfs_zip(self, key: str, ext: str = "pdf") -> Path:
        return self.lfs / self.zip_rel(key, ext=ext)
