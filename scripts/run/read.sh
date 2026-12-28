#!/bin/bash
# (text_run/ls2014.sh until December 28, 2026.) A folder of lists read: its text PDFs (free) and the scans (IndicOCR, paid, by batch), at the same time.
#   scripts/run/read.sh              start, or go on after a stop (Ctrl+C is safe: nothing is paid for twice)
#   scripts/run/read.sh --status     how far it has got, and what the OCR has cost
#   PAY=0 scripts/run/read.sh        the same with no OCR sent: only its price
#   LISTS=<folder>           needed: the folder with text.tsv and ocr.tsv (finish.sh gives each of plan/'s);  TEXT_FIRST=1: the scans after all the text
# Each state is a run of its own, so the big states' batches go side by side. Logs: <folder>/logs/<state>.log
set -u
self="$(cd "$(dirname "$0")" && pwd)/$(basename "$0")"; . "$(dirname "$self")/../env.sh"
L="${LISTS:-}"; [ -f "$L/ocr.tsv" ] || { echo "LISTS=<a folder with text.tsv and ocr.tsv>"; exit 1; }
case $L in /*) ;; *) echo "LISTS must be a full path"; exit 1;; esac; PAY="${PAY:-1}"; MAX="${MAX_COST:-8}"  # dollars: no single batch may cost more
ENVF="${ENVF:-$EC/mh-form20/.env}"  # IndicOCR's settings, as Maharashtra's run used them
mkdir -p "$L/logs" "$L/done"
status() {
  for k in text ocr; do for s in $(cut -f1 "$L/$k.tsv" | sort -u); do
    n=$(awk -F'\t' -v s="$s" '$1==s' "$L/$k.tsv" | wc -l | tr -d ' ')
    if [ -f "$L/done/$k.$s" ]; then w="$(cat "$L/done/$k.$s")"; else w="$(tail -1 "$L/logs/$s.log" 2>/dev/null | cut -c1-110)"; fi
    printf '%-5s %-4s %4s Forms  %s\n' "$k" "$s" "$n" "${w:-not started}"
  done; done
  "$VENV/bin/python" - "$EC" $(cut -f1 "$L/ocr.tsv" | sort -u) <<'P'
import json, os, sys
c = n = o = 0
for s in sys.argv[2:]:
  p = f"{sys.argv[1]}/{s}-form20/flow/form20/build_doc_/batches.json"
  for b in json.load(open(p)) if os.path.exists(p) else []:
    c += b.get("cost") or 0; n += len(b["keys"]); o += b["state"] == "open"
print(f"OCR so far: {n:,} strips sent, about ${c:.2f}, {o} batches still open")
P
}
[ "${1:-}" = "--status" ] && { status; exit 0; }
if [ "$(uname)" = Darwin ] && [ -z "${CAFFEINATED:-}" ]; then CAFFEINATED=1 exec caffeinate -i "$self" "$@"; fi
if [ -f "$L/lock" ] && kill -0 "$(cat "$L/lock")" 2>/dev/null; then echo "already running (process $(cat "$L/lock"))"; exit 1; fi
if pgrep -f "docflow run" >/dev/null 2>&1; then echo "another docflow run is going on; let it finish first"; exit 1; fi
[ -x "$VENV/bin/docflow" ] || { echo "no $VENV: run scripts/run/text.sh once first"; exit 1; }
[ "$PAY" = 0 ] || [ -f "$ENVF" ] || { echo "no $ENVF: IndicOCR's settings are read from it"; exit 1; }
echo $$ > "$L/lock"
export PATH="$VENV/bin:$PATH" DOCFLOW=docflow DOCFLOW_CHUNK=5 FORM20_PAGES="$WORK/todo.tsv"

prepare() {  # kind, state: the PDFs in place, listed, and the free steps run over them
  local k=$1 s=$2 repo="$EC/$2-form20" task="$EC/$2-form20/flow/form20/build_doc_" key rel e dir
  mkdir -p "$task/logs" "$repo/import" "$repo/export/form20/build_doc_/responses"
  [ -e "$task/responses" ] || [ -L "$task/responses" ] || ln -s ../../../export/form20/build_doc_/responses "$task/responses"
  [ -f "$L/$s.before" ] || { grep -v '^#' "$repo/import/pdfs.txt" 2>/dev/null || true; } > "$L/$s.before"
  echo "# $s: this run's Forms" > "$repo/import/pdfs.txt"
  while IFS=$'\t' read -r _ key _ rel; do
    e=$(echo "$key" | cut -d. -f2); dir="$repo/import/pdfs/$s/form20/$e"; mkdir -p "$dir"
    if [ ! -e "$dir/$key.pdf" ]; then
      cp -cp "$ORG/$rel" "$dir/$key.pdf.part" 2>/dev/null || cp -p "$ORG/$rel" "$dir/$key.pdf.part" || { echo "not copied: $rel"; continue; }
      mv "$dir/$key.pdf.part" "$dir/$key.pdf"
    fi
    echo "$s/form20/$e/$key" >> "$repo/import/pdfs.txt"
  done < <(awk -F'\t' -v s="$s" '$1==s' "$L/$k.tsv")
  grep -v '^#' "$repo/import/pdfs.txt" > "$L/$s.new"
  ( cd "$task" && docflow input src/flow.yml --from ../../../import > logs/info.input.log 2>&1 \
    && DOCFLOW_SAVES=once DOCFLOW_DEFER="$task/logs/deferred.jsonl" ecform20 jobs --jobs "${JOBS:-2}" --flow src/flow.yml > logs/jobs.read.log 2>&1 )
  local rc=$?
  { cat "$L/$s.before" "$L/$s.new"; } | sort -u > "$L/$s.all"  # the list as it was, with these added
  { echo "# $(wc -l < "$L/$s.all" | tr -d ' ') Forms"; cat "$L/$s.all"; } > "$repo/import/pdfs.txt"
  return $rc
}
say() { echo "$(date '+%d %b %H:%M')  $*"; }

text() {
  local s
  for s in $(cut -f1 "$L/text.tsv" | sort -u); do
    [ -f "$L/done/text.$s" ] && continue
    say "$s: reading its text PDFs" | tee -a "$L/logs/$s.log"
    if prepare text "$s" >> "$L/logs/$s.log" 2>&1; then say "text read" | tee -a "$L/logs/$s.log" > "$L/done/text.$s"; say "$s: text read"
    else say "$s: text not finished; see $EC/$s-form20/flow/form20/build_doc_/logs/jobs.read.log"; fi
  done
}
ocr() {
  local rc k s=$1 task="$EC/$1-form20/flow/form20/build_doc_" log="$L/logs/$1.log" t pay=""
  [ -f "$L/done/ocr.$s" ] && return
  while [ -d "$WORK/checkin/busy.$s" ] && kill -0 "$(cat "$WORK/checkin/busy.$s/pid" 2>/dev/null)" 2>/dev/null; do sleep 20; done  # being checked in
  say "$s: the free steps first" >> "$log"
  prepare ocr "$s" >> "$log" 2>&1 || say "$s: some Forms failed in the free steps; going on" >> "$log"
  cd "$task" || return
  case $s in ka) k=kar;; gj) k=guj;; tg) k=tel;; mh) k=mah;; *) k=$s;; esac  # the OCR service's name for it, from before the codes changed
  export DOCFLOW_WORKSPACE="$k-form20-build_doc_"
  "$VENV/bin/python" - "$L/$s.new" > logs/read.files <<'P'
import json, pathlib, sys
want = {x.strip().rsplit("/", 1)[-1] for x in open(sys.argv[1]) if x.strip()}
for p in sorted(pathlib.Path("output").glob("*.status.json")):
  r = json.loads(p.read_text(encoding="utf-8"))
  if (r.get("name") or "").split(".pdf")[0] in want and r.get("file_id"):
    print(r["file_id"])
P
  say "$s: $(wc -l < logs/read.files | tr -d ' ') Forms to IndicOCR" | tee -a "$log"
  if [ -s "$L/force.tsv" ] && [ ! -f "$L/done/force.$s" ]; then  # read before as if they had no scan: read again, once
    awk -F'\t' -v s="$s" '$1==s{print $3}' "$L/force.tsv" > logs/force.files
    if [ -s logs/force.files ]; then
      say "$s: $(wc -l < logs/force.files | tr -d ' ') Forms whose pages were left unread, again" >> "$log"
      DOCFLOW_DEFER="$task/logs/deferred.jsonl" docflow run src/flow.yml --files logs/force.files --force scan_split --progress off >> "$log" 2>&1
    fi
    [ "$PAY" = 0 ] || : > "$L/done/force.$s"
  fi
  for t in 1 2 3 4 5 6; do
    # strips IndicOCR has refused each of the three times they were sent (HTTP 400): not sent again, their pages read without them
    "$VENV/bin/python" - >> "$log" 2>&1 <<'P'
import collections, json, os
b = json.load(open("batches.json")) if os.path.exists("batches.json") else []
if b and not b[-1].get("answers") and b[-1]["state"] == "done":
  n = collections.Counter(k for x in b for k in x["keys"])
  had = set(open("refused.txt").read().split()) if os.path.exists("refused.txt") else set()
  new = {k for k in b[-1]["keys"] if n[k] >= 3} - had
  if new:
    open("refused.txt", "w").write("\n".join(sorted(had | new)) + "\n")
    print(f"{len(new)} strips IndicOCR refuses: their pages are read without them (refused.txt)")
P
    if [ "$PAY" = 0 ]; then docflow run src/flow.yml --batches --files logs/read.files --progress off >> "$log" 2>&1
      say "$s: $(grep -h 'not sent' "$log" | tail -1)"; return; fi
    MAX=$("$SCRIPTS/run/spent.sh" left)
    awk "BEGIN{exit !($MAX < 0.1)}" && { say "$s: the budget is spent; not sent"; return; }
    [ -f "$WORK/plan/modal_disabled" ] && { say "$s: not sent (Modal disabled)"; return; }
    uv run --no-project --env-file "$ENVF" -- "$VENV/bin/docflow" run src/flow.yml --batches --files logs/read.files \
      --pay indic --batch-wait 12h --max-cost "$MAX" --progress off >> "$log" 2>&1; rc=$?
    if [ $rc -le 1 ] && [ ! -s waiting.txt ]; then
      say "OCR done" | tee -a "$log" > "$L/done/ocr.$s"; say "$s: OCR done"; ecform20 report . > logs/report.log 2>&1; return
    fi
    [ $rc -eq 3 ] && { say "$s: IndicOCR's account is out of money; stopped" | tee -a "$log"; return; }
    if [ $rc -eq 5 ] && tail -60 "$log" | grep -q "is disabled"; then  # no use trying: Modal has shut the OCR's workspace
      echo "$(date '+%d %b %H:%M')" > "$WORK/plan/modal_disabled"; say "$s: Modal says the OCR's workspace is disabled; stopped" | tee -a "$log"; return
    fi
    say "$s: try $t ended (code $rc) with Forms still waiting; again in 3 minutes" | tee -a "$log"; sleep 180
  done
  say "$s: OCR not finished; see $log"
}
stop() { trap - INT TERM; echo; echo "stopping..."; kill 0 2>/dev/null; }
trap 'rm_lock; stop' INT TERM
rm_lock() { : > "$L/lock"; }
say "$(basename "$L"): $(wc -l < "$L/text.tsv" | tr -d ' ') text PDFs, $(wc -l < "$L/ocr.tsv" | tr -d ' ') scans"
if [ "${TEXT_FIRST:-0}" = 1 ]; then text; else text & sleep 5; fi
if [ "${1:-}" = "--text" ]; then rm_lock; say "end of the text PDFs"; exit 0; fi
for s in $(awk -F'\t' '{p[$1]+=$3} END{for(s in p) print p[s], s}' "$L/ocr.tsv" | sort -rn | cut -d' ' -f2); do
  while [ "$(jobs -r | wc -l)" -ge "${STATES:-8}" ]; do sleep 10; done  # so many states at a time
  ocr "$s" & sleep 2
done
wait
rm_lock; say "end"; status
