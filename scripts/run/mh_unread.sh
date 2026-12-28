#!/bin/bash
# Maharashtra's Forms whose scanned pages carry a scanner's hidden text, left unread until December 26, 2026:
#   scripts/run/mh_unread.sh ls    its Lok Sabha Forms (plan/mh-ls.tsv);   scripts/run/mh_unread.sh ae    Assembly 2024's (plan/mh-ae.tsv)
# Run with WORK's environment and Maharashtra's .env. Safe to run again.
. "$(cd "$(dirname "$0")" && pwd)/../env.sh"; what="mh-${1:-ls}"; list="$WORK/plan/$what.tsv"; mkdir -p plan/done plan/logs
[ -f "$list" ] || { echo "ls or ae?"; exit 1; }
[ -f "plan/done/$what" ] && { echo "$what: done already"; exit 0; }
if pgrep -f "docflow run" >/dev/null 2>&1; then echo "another docflow run is going on; let it finish first"; exit 1; fi
cd "$EC/mh-form20/flow/form20/build_doc_" || exit 1; mkdir -p logs
export PATH="$VENV/bin:$PATH" DOCFLOW_SAVES=once DOCFLOW_CHUNK=5 DOCFLOW_WORKSPACE="mah-form20-build_doc_"
ENVF="${ENVF:-$EC/mh-form20/.env}"; log="$WORK/plan/logs/$what.log"; cut -f2 "$list" > "$WORK/plan/logs/$what.files"
while IFS=$'\t' read -r key _; do  # the sources' links, where a later make input took them away
  e=$(echo "$key" | cut -d. -f2); f="input/pdfs/mh/form20/$e/$key.pdf"
  [ -e "$f" ] || { mkdir -p "$(dirname "$f")"; ln -sfn "../../../../../../../../import/pdfs/mh/form20/$e/$key.pdf" "$f"; }
done < "$list"
if [ ! -f "$WORK/plan/done/$what.force" ]; then
  echo "$what: $(wc -l < "$list" | tr -d ' ') Forms, their pages listed for OCR"
  DOCFLOW_DEFER="$PWD/logs/deferred.jsonl" docflow run src/flow.yml --files "$WORK/plan/logs/$what.files" --force scan_split --progress off >> "$log" 2>&1
  : > "$WORK/plan/done/$what.force"
fi
left=$("$SCRIPTS/run/spent.sh" left); awk "BEGIN{exit !($left < 0.1)}" && { echo "$what: the budget is spent; not sent"; exit 0; }
echo "$what: to IndicOCR"
uv run --no-project --env-file "$ENVF" -- "$VENV/bin/docflow" run src/flow.yml --batches --files "$WORK/plan/logs/$what.files" \
  --pay indic --batch-wait 12h --max-cost "$left" --progress off >> "$log" 2>&1
if [ $? -le 1 ] && [ ! -s waiting.txt ]; then : > "$WORK/plan/done/$what"; echo "$what: OCR done"; else echo "$what: not finished; see $log, and run this again"; fi
