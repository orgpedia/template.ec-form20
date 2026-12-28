#!/bin/bash
# (text_run/run.sh until December 28, 2026.) Every remaining text Form 20 PDF read by build_doc_ (docflow, ecform20), into the state repositories
# (<state>-form20): new Forms are added to those already there. Free: paid OCR calls are only listed.
#   scripts/run/text.sh                  every state, the smallest first; Ctrl+C stops it, run it again to go on
#   scripts/run/text.sh ka tg          only these states;  scripts/run/text.sh ka.ae-2008   only this election
#   JOBS=3 scripts/run/text.sh           runs side by side (default: the Mac's physical cores)
#   scripts/run/text.sh --status         how far it has got
set -u
self="$(cd "$(dirname "$0")" && pwd)/$(basename "$0")"; . "$(dirname "$self")/../env.sh"
mkdir -p done lists
status() {
  local n f; n=0
  for f in done/*; do [ -f "$f" ] && n=$((n + $(cat "$f"))); done
  echo "elections finished: $(ls done | wc -l | tr -d ' ') of $(cut -f1,2 todo.tsv | sort -u | wc -l | tr -d ' ')   Forms in them: $n of $(wc -l < todo.tsv | tr -d ' ')"
}
if [ "${1:-}" = "--status" ]; then status; exit 0; fi
if [ -f lock ] && kill -0 "$(cat lock)" 2>/dev/null && [ "$(cat lock)" != "$$" ]; then echo "already running (process $(cat lock))"; exit 1; fi
if [ "$(uname)" = Darwin ] && [ -z "${CAFFEINATED:-}" ]; then CAFFEINATED=1 exec caffeinate -i "$self" "$@"; fi
echo $$ > lock
if pgrep -f "docflow run" >/dev/null 2>&1; then echo "another docflow run is going on; let it finish first"; : > lock; exit 1; fi
JOBS="${JOBS:-$(sysctl -n hw.physicalcpu 2>/dev/null || nproc)}"
setup
# each GovDoc file kept in memory through its steps and written once; 5 Forms at a time, so a stop loses little
export PATH="$VENV/bin:$PATH" DOCFLOW=docflow DOCFLOW_SAVES=once DOCFLOW_CHUNK=5 FORM20_PAGES="$WORK/todo.tsv"
s=""
relist() {  # import/pdfs.txt as it was before, with this run's Forms added
  [ -n "$s" ] && [ -f "lists/$s.before" ] || return 0
  { cat "lists/$s.before"; [ -f "lists/$s.added" ] && cat "lists/$s.added"; } | grep -v '^#' | sort -u > "lists/$s.now"
  { echo "# $(wc -l < "lists/$s.now" | tr -d ' ') Forms: the list before, with text_run's"; cat "lists/$s.now"; } > "$EC/$s-form20/import/pdfs.txt"
}
trap 'relist; : > lock; echo; echo "stopped; run it again to go on"; status; exit 130' INT TERM
want="$*"; [ -n "$want" ] || want=$(cut -f1 todo.tsv | uniq)
for w in $want; do
  s="${w%%.*}"; only=""; [ "$w" != "$s" ] && only="${w#*.}"
  repo="$EC/$s-form20"; task="$repo/flow/form20/build_doc_"
  grep -q "^$s	" todo.tsv || { echo "$s: nothing left to read"; continue; }
  [ -f "$task/src/flow.yml" ] || { echo "$s: no flow in $repo"; continue; }
  mkdir -p "$task/logs" "$repo/export/form20/build_doc_/responses"
  [ -e "$task/responses" ] || [ -L "$task/responses" ] || ln -s ../../../export/form20/build_doc_/responses "$task/responses"
  [ -f "lists/$s.before" ] || { [ -f "$repo/import/pdfs.txt" ] && cat "$repo/import/pdfs.txt" || true; } > "lists/$s.before"
  [ -e "$task/cache" ] || touch "lists/$s.newcache"
  export DOCFLOW_DEFER="$task/logs/deferred.jsonl"
  ran=0
  for e in $(awk -F'\t' -v s="$s" '$1==s{print $2}' todo.tsv | uniq); do
    [ -n "$only" ] && [ "$e" != "$only" ] && continue
    [ -f "done/$s.$e" ] && continue
    ran=1; dir="$repo/import/pdfs/$s/form20/$e"; mkdir -p "$dir"; bad=0
    echo "# $s $e" > "$repo/import/pdfs.txt"
    while IFS=$'\t' read -r _ _ key _ rel; do
      if [ ! -e "$dir/$key.pdf" ]; then  # a clone on APFS: no disk used
        cp -cp "$ORG/$rel" "$dir/$key.pdf.part" 2>/dev/null || cp -p "$ORG/$rel" "$dir/$key.pdf.part" || { bad=$((bad + 1)); continue; }
        mv "$dir/$key.pdf.part" "$dir/$key.pdf"
      fi
      echo "$s/form20/$e/$key" >> "$repo/import/pdfs.txt"
    done < <(awk -F'\t' -v s="$s" -v e="$e" '$1==s && $2==e' todo.tsv)
    [ $bad -gt 0 ] && echo "    $bad PDFs could not be copied"
    n=$(($(wc -l < "$repo/import/pdfs.txt") - 1)); echo "$(date '+%d %b %H:%M')  $s $e: $n Forms"
    ( cd "$task" && docflow input src/flow.yml --from ../../../import > logs/info.input.log 2>&1 \
      && ecform20 jobs --jobs "$JOBS" --flow src/flow.yml > "logs/jobs.$e.log" 2>&1 ); rc=$?
    if [ $rc -eq 0 ] && [ $bad -eq 0 ]; then
      echo "$n" > "done/$s.$e"; grep -v '^#' "$repo/import/pdfs.txt" >> "lists/$s.added"
    else echo "    not finished (code $rc): $task/logs/jobs.$e.log"; fi
  done
  relist
  if [ $ran = 1 ]; then
    [ -f "lists/$s.newcache" ] && rm -rf "$task/cache"  # the free text answers, made again when needed (9 GB in all)
    ( cd "$task" && ecform20 report . > logs/report.log 2>&1; ecform20 sample > logs/sample.log 2>&1
      [ -f review/f20_rows.md ] && grep '^| ' review/f20_rows.md )
  fi
done
: > lock
echo "$(date '+%d %b %H:%M')  end of the list"; status
