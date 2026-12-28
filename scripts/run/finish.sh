#!/bin/bash
# The scans to read (the person's decision, December 26, 2026): every Lok Sabha one of 2014 and later, then the Assemblies after 2020,
# the newest first. By IndicOCR (paid). The rest (Assemblies to 2020, Assembly by-elections) waits in plan/later.tsv.
#   BUDGET=60 scripts/run/finish.sh      both, in that order; nothing more is sent once about that many dollars are spent (since December 26)
#   scripts/run/finish.sh ls             the Lok Sabha ones only;   scripts/run/finish.sh ae   the Assemblies only
#   scripts/run/finish.sh --status       how far it has got, and the cost
# Safe to stop (Ctrl+C) and run again: nothing is paid for twice.
self="$(cd "$(dirname "$0")" && pwd)/$(basename "$0")"; . "$(dirname "$self")/../env.sh"
ls plan/[0-9]*/ocr.tsv >/dev/null 2>&1 || { echo "no lists in $WORK/plan: scripts/run/lists.sh first"; exit 1; }
if [ "${1:-}" = "--status" ]; then
  for g in plan/[0-9]*; do echo "== $(basename "$g")"; LISTS="$WORK/$g" "$SCRIPTS/run/read.sh" --status | grep '^ocr'; done
  echo "== Maharashtra: $(ls plan/done 2>/dev/null | grep -v force | tr '\n' ' ')"; "$SCRIPTS/run/spent.sh"; exit 0
fi
if [ "$(uname)" = Darwin ] && [ -z "${CAFFEINATED:-}" ]; then CAFFEINATED=1 exec caffeinate -i "$self" "$@"; fi
export BUDGET="${BUDGET:-}" TEXT_FIRST=1 STATES="${STATES:-8}"
trap 'exit 130' INT TERM
rm -f plan/modal_disabled
shut() { [ -f plan/modal_disabled ] && { echo; echo "STOPPED: Modal says the OCR's workspace is disabled. Look at billing on modal.com, then run this again."; "$SCRIPTS/run/spent.sh"; exit 1; }; }
for w in ${*:-ls ae}; do
  case $w in ls) gs="plan/0*";; ae) gs="plan/1*";; *) echo "ls or ae?"; exit 1;; esac
  for g in $gs; do echo "=== $(basename "$g")"; LISTS="$WORK/$g" "$SCRIPTS/run/read.sh" || exit 1; shut; done
  echo "=== Maharashtra"; "$SCRIPTS/run/mh_unread.sh" "$w"
done
"$SCRIPTS/run/spent.sh"
