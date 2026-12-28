#!/bin/bash
# The lists of what is left to read, made from the repositories themselves (ecform20 unread): each state's PDFs in import/ with no
# finished GovDoc file. Nothing is run or paid for.
#   scripts/run/lists.sh            into WORK/plan.new, to look at beside WORK/plan
#   scripts/run/lists.sh --use      into WORK/plan (the lists there before kept in WORK/plan.before.<time>); its done marks begin again
# The groups are finish.sh's: 01 to 04 the Lok Sabha of 2014, 2019, 2024 and by-elections; 11 to 16 the Assemblies of 2026 to 2021; later.tsv
# every other. In each: ocr.tsv (scans, paid), text.tsv (free), force.tsv (empty). Maharashtra's (mh-*.tsv) stay as they are: its Forms are read
# but for pages with hidden text. Measure new PDFs first: make pdfinfo in their repository.
set -u
self="$(cd "$(dirname "$0")" && pwd)/$(basename "$0")"; . "$(dirname "$self")/../env.sh"; setup
new="$WORK/plan.new"; rm -rf "$new"; mkdir -p "$new"
if pgrep -f "docflow run" >/dev/null 2>&1; then echo "a docflow run is going on: let it finish first"; exit 1; fi
states=$(for d in "$EC"/*-form20; do s=$(basename "$d"); s=${s%-form20}; [ "$s" != template.ec ] && [ -d "$d/flow" ] && echo "$s"; done)
for k in scan text; do
  echo "$states" | xargs -P 6 -I% sh -c 'cd "$1/%-form20" && "$2/bin/ecform20" unread --kind '$k' > "$3/%.'$k'" 2>> "$3/log"' x "$EC" "$VENV" "$new" || exit 1
  cat "$new"/*.$k > "$new/all.$k.tsv"; rm -f "$new"/*.$k
done
"$VENV/bin/python" - "$new" <<'P'
import pathlib, sys
new = pathlib.Path(sys.argv[1])
GROUP = {"ge-2014": "01-ls2014", "ge-2019": "02-ls2019", "ge-2024": "03-ls2024"} | {f"ae-{y}": f"{2037 - y}-ae{y}" for y in range(2021, 2027)}
names = ["01-ls2014", "02-ls2019", "03-ls2024", "04-ls-by", *(f"{2037 - y}-ae{y}" for y in range(2026, 2020, -1))]
rows = {(g, k): [] for g in names for k in ("ocr", "text")} | {("later", "ocr"): [], ("later", "text"): []}
for kind, k in (("scan", "ocr"), ("text", "text")):
  for line in (new / f"all.{kind}.tsv").read_text(encoding="utf-8").splitlines():
    e = line.split("\t")[1].split(".")[1]
    rows["04-ls-by" if e.startswith("gb-") and e[3:] >= "2014" else GROUP.get(e, "later"), k].append(line + "\n")
  (new / f"all.{kind}.tsv").unlink()
for g in names:
  (new / g).mkdir()
  (new / g / "force.tsv").write_text("")
  for k in ("ocr", "text"):
    (new / g / f"{k}.tsv").write_text("".join(rows[g, k]), encoding="utf-8")
(new / "later.tsv").write_text("".join(rows["later", "ocr"]), encoding="utf-8")
(new / "later.text.tsv").write_text("".join(rows["later", "text"]), encoding="utf-8")
for g in [*names, "later"]:
  print(f"{g:12}{len(rows[g, 'ocr']):6} scans, {sum(int(x.split(chr(9))[2]) for x in rows[g, 'ocr']):7} pages {len(rows[g, 'text']):6} text PDFs")
P
if [ "${1:-}" = "--use" ]; then
  [ -d "$WORK/plan" ] && { old="$WORK/plan.before.$(date +%Y%m%d-%H%M%S)"; mv "$WORK/plan" "$old"; cp -p "$old"/mh-*.tsv "$new"/ 2>/dev/null; [ -d "$old/done" ] && cp -Rp "$old/done" "$new/done"; }
  mv "$new" "$WORK/plan"; echo "in use: $WORK/plan"
fi
