# The folders, in one place, for every script here (sourced, not run; spec.md §E0). Each can be set in the environment.
#   EC     the folder of the state repositories, <code>-form20        default: the one this repository is in
#   ORG    the folder that holds EC, and the downloads the lists name  default: EC's parent
#   WORK   the runs' own files, never in git: the lists (todo.tsv, plan/), done/, lists/, checkin/ (logs), .venv, code/
#          default: EC/text_run
#   VENV   the environment with docflow, unipdf and this repository's ecform20    default: WORK/.venv, made when missing
TEMPLATE="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"; SCRIPTS="$TEMPLATE/scripts"
EC="${EC:-$(dirname "$TEMPLATE")}"; ORG="${ORG:-$(dirname "$EC")}"; WORK="${WORK:-$EC/text_run}"; VENV="${VENV:-$WORK/.venv}"
export EC ORG WORK VENV
mkdir -p "$WORK" && cd "$WORK" || exit 1
setup() {  # the environment, once: docflow and unipdf with the speed changes from WORK/code/ while it is there, else the checkouts
  [ -x "$VENV/bin/docflow" ] && [ -x "$VENV/bin/ecform20" ] && return 0
  local doc="$ORG/doc" uni="$ORG/unipdf"
  [ -d "$WORK/code/doc" ] && doc="$WORK/code/doc"; [ -d "$WORK/code/unipdf" ] && uni="$WORK/code/unipdf"
  echo "setting up (once)..."
  uv venv -q --allow-existing --python 3.12 "$VENV" && uv pip install -q --python "$VENV/bin/python" -e "$uni" \
    -e "$doc/packages/govdoc" -e "$doc/packages/docflow[ocr,unipdf,indic,scans]" -e "$TEMPLATE/packages/ecform20" \
    || { echo "setup failed"; exit 1; }
}
