#!/bin/bash
# Every state's downloads into its repository's import/, the files cloned (APFS: no disk used) and each one's SHA-1
# taken (spec.md §E16). Run on the Mac, from anywhere; safe to run again (what is in place is left).
#   bash ~/orgpedia/ec-form20/template.ec-form20/scripts/take_all_downloads.sh [code ...]     (none: every state)
set -u
HERE="$(cd "$(dirname "$0")/.." && pwd)"          # template.ec-form20
ROOT="$(dirname "$HERE")"                         # ec-form20
DATA="${DATA:-$(dirname "$ROOT")/data_ec_form20}"  # ~/orgpedia/data_ec_form20
PKG="$HERE/packages/ecform20"
(cd "$PKG" && uv sync -q) || exit 1
codes=("$@")
[ ${#codes[@]} -eq 0 ] && codes=($(cd "$ROOT" && ls -d *-form20 | sed 's/-form20$//' | grep -v '^mah$'))
for c in "${codes[@]}"; do
  repo="$ROOT/$c-form20"; data="$DATA/${c}form20/data"
  [ -d "$data" ] || { echo "$c: no downloads ($data)"; continue; }
  echo "== $c"
  (cd "$repo" && uv run --project "$PKG" -q ecform20 take_downloads --from "$data" --files clone --hash) | sed 's/^/   /'
done
