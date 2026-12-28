"""states.yml's entries for every state of data_ec_form20 (the downloads), Maharashtra's kept as it is. Used once, on December 20;
states.yml has been edited by hand since.

    python scripts/states_from_downloads.py ~/orgpedia/data_ec_form20 > /tmp/states.yml

Each state: its name, whether a state or a union territory, and its elections as the downloads have them
(form20/<election>/<year>/), each with its house and topic; no counting day yet (``record_date`` is the first day of
its year until one is set here). No flow: these repositories are taken only as far as import/.
"""

import csv
import re
import sys
from pathlib import Path

NAMES = {
  "ap": ("Andhra Pradesh", "state"), "ar": ("Arunachal Pradesh", "state"), "as": ("Assam", "state"),
  "br": ("Bihar", "state"), "cg": ("Chhattisgarh", "state"), "ga": ("Goa", "state"), "gj": ("Gujarat", "state"),
  "hr": ("Haryana", "state"), "hp": ("Himachal Pradesh", "state"), "jh": ("Jharkhand", "state"),
  "ka": ("Karnataka", "state"), "kl": ("Kerala", "state"), "mp": ("Madhya Pradesh", "state"),
  "mh": ("Maharashtra", "state"), "mn": ("Manipur", "state"), "ml": ("Meghalaya", "state"),
  "mz": ("Mizoram", "state"), "nl": ("Nagaland", "state"), "od": ("Odisha", "state"), "pb": ("Punjab", "state"),
  "rj": ("Rajasthan", "state"), "sk": ("Sikkim", "state"), "tn": ("Tamil Nadu", "state"),
  "tg": ("Telangana", "state"), "tr": ("Tripura", "state"), "up": ("Uttar Pradesh", "state"),
  "uk": ("Uttarakhand", "state"), "wb": ("West Bengal", "state"), "an": ("Andaman and Nicobar Islands", "ut"),
  "ch": ("Chandigarh", "ut"), "dd": ("Dadra and Nagar Haveli and Daman and Diu", "ut"), "dl": ("Delhi", "ut"),
  "jk": ("Jammu and Kashmir", "ut"), "ld": ("Lakshadweep", "ut"), "py": ("Puducherry", "ut"),
}
FOLDER = {"gj": "guj", "ka": "kar", "tg": "tel"}  # the downloads' folders keep the codes of before December 26
CODE = {"assembly": "ae", "parliament": "ge", "assembly_bye": "ab", "parliament_bye": "gb"}


def topic(name: str, code: str, year: str) -> str:
  y = year if year.isdigit() else "(year not known)"
  return {"ae": f"{name} Assembly {y}", "ge": f"Lok Sabha {y}", "ab": f"{name} Assembly by-elections {y}",
          "gb": f"Lok Sabha by-elections {y}"}[code]


def elections(data: Path) -> dict[str, dict]:
  out = {}
  parts = set()
  f20 = data / "form20"
  if f20.is_dir():
    for e in f20.iterdir():
      if e.is_dir() and e.name in CODE:
        for y in e.iterdir():
          if y.is_dir():
            parts.add((e.name, y.name))
  m = data / "manifest.csv"
  if m.exists():  # the elections the site listed but nothing came of
    for r in csv.DictReader(m.open(encoding="utf-8", errors="replace")):
      if r.get("category") == "form20" and r.get("election") in CODE:
        parts.add((r["election"], (r.get("year") or "year_unknown")))
  for e, y in sorted(parts, key=lambda x: (x[1], x[0])):
    yy = y if re.fullmatch(r"\d{4}", y) else "unknown"
    out[f"{CODE[e]}-{yy}"] = (e, yy)
  return out


def main() -> None:
  root = Path(sys.argv[1]).expanduser()
  print("# Every state's settings (spec.md §E5a), by its code; copier renders a state's entry into its state.yml.")
  print("# Written for the states of data_ec_form20 by scripts/states_from_downloads.py (December 20), Maharashtra's")
  print("# by hand (mahform20_old's). A state's elections: those its downloads have; a counting day (counted_on) is")
  print("# added when known. flow: whether the repository has the flow (only Maharashtra's so far: the others are")
  print("# taken only as far as import/).")
  print()
  for code in sorted(NAMES):
    if code == "mh":
      print("mh: !include-mh\n")
      continue
    name, kind = NAMES[code]
    data = root / f"{FOLDER.get(code, code)}form20" / "data"
    es = elections(data) if data.is_dir() else {}
    print(f"{code}:")
    print(f"  name: {name}")
    print(f"  kind_of_place: {kind}")
    print(f"  repository: orgpedia/{code}-form20")
    print(f"  doc_type: {code}_form20")
    print(f"  id_prefix: {code.upper()}F20_")
    print("  flow: false")
    print("  publisher: {}")
    if not es:
      print("  elections: {}")
    else:
      print("  elections:")
      for c, (e, y) in es.items():
        print(f"    {c}: {{topic: \"{topic(name, c[:2], y)}\"}}")
    print()


if __name__ == "__main__":
  main()
