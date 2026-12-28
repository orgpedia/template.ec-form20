#!/bin/bash
# Every state's downloads into its repository's import/, the files cloned (APFS: no disk used) and each one's SHA-1
# taken (spec.md §E16). Run on the Mac, from anywhere; safe to run again (what is in place is left).
#   bash ~/orgpedia/ec-form20/template.ec-form20/scripts/take_all_downloads.sh [code ...]     (none: every state but
#   Maharashtra, which has no downloads there);   VENV=<environment>: that one's ecform20, instead of the package's own
set -u
HERE="$(cd "$(dirname "$0")/.." && pwd)"          # template.ec-form20
ROOT="$(dirname "$HERE")"                         # ec-form20
DATA="${DATA:-$(dirname "$ROOT")/data_ec_form20}"  # ~/orgpedia/data_ec_form20
PKG="$HERE/packages/ecform20"
if [ -n "${VENV:-}" ]; then run="$VENV/bin/ecform20"; else (cd "$PKG" && uv sync -q) || exit 1; run="uv run --project $PKG -q ecform20"; fi
folder() { case $1 in ka) echo kar;; gj) echo guj;; tg) echo tel;; *) echo "$1";; esac; }  # the downloads keep the codes of before December 26
codes=("$@")
[ ${#codes[@]} -eq 0 ] && codes=($(cd "$ROOT" && /bin/ls -d *-form20 | sed 's/-form20$//' | grep -vE '^(mh|template[.]ec)$'))
for c in "${codes[@]}"; do
  repo="$ROOT/$c-form20"; data="$DATA/$(folder "$c")form20/data"
  [ -d "$data" ] || { echo "$c: no downloads ($data)"; continue; }
  echo "== $c"
  (cd "$repo" && $run take_downloads --from "$data" --files clone --hash) | sed 's/^/   /'
done
