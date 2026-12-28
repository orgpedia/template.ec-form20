#!/bin/bash
# (text_run/checkin.sh until December 28, 2026.) Checks the work in (spec.md §E8): on Hugging Face (Orgpedia/ec-form20) the large files, each state's PDFs, GovDoc files and
# paid answers; on GitHub the small ones, the code and spec, and each state's records and its CSV files (csv/).
#   scripts/checkin.sh status            what is read here, and what is on Hugging Face and GitHub, a line a state
#   scripts/checkin.sh code              template.ec-form20 (code, spec) committed and pushed [MESSAGE=...; TRAILER=... a last line, for the states' commits too]
#   scripts/checkin.sh data              every state's Forms read so far;  scripts/checkin.sh data kl br  only these
#   scripts/checkin.sh lay kl            laid out for check-in, LFS/ and csv/ made; nothing committed or sent (no code: every state)
#   scripts/checkin.sh try kl            the same without sending anything: exported, packed in LFS/, the CSVs made, committed here
#   NEW=public scripts/checkin.sh data   a state with no repository on GitHub gets a public one (its CSVs can then be read by anyone);
#                                  NEW=private; default: none made, committed here only
# Runs beside scripts/run/finish.sh: a state whose scans are being read is left for the next time. Forms still waiting for OCR stay out.
# Safe to stop and run again. Uses WORK's environment (scripts/env.sh), and HF_TOKEN from Maharashtra's .env (or hf auth login).
set -u
self="$(cd "$(dirname "$0")" && pwd)/$(basename "$0")"; . "$(dirname "$self")/env.sh"
export PATH="$VENV/bin:$PATH" GIT_TERMINAL_PROMPT="${GIT_TERMINAL_PROMPT:-1}"
what="${1:-}"; [ $# -gt 0 ] && shift
say() { echo "$(date '+%d %b %H:%M')  $*"; }
mkdir -p checkin
commit() {  # folder, message: whatever changed there
  git -C "$1" add -A || return 1
  if git -C "$1" diff --cached --quiet; then echo "    nothing new to commit"; else git -C "$1" commit -q -m "$2" ${TRAILER:+-m "$TRAILER"} || return 1; echo "    committed: $2"; fi
}

if [ "$what" = code ]; then
  say "template.ec-form20"; v=$(sed -n 's/^\*\*Version:\*\* \([0-9.]*\).*/\1/p' "$TEMPLATE/spec.md" | head -1)
  commit "$TEMPLATE" "${MESSAGE:-${v:-the code}: the spec, the code and the run scripts as they stand}" || exit 1
  git -C "$TEMPLATE" push -q -u origin HEAD && echo "    pushed" || echo "    NOT pushed: is there a repository orgpedia/template.ec-form20 on GitHub?"
  exit 0
fi

if [ "$what" = status ]; then
  "$VENV/bin/python" - "$EC" <<'P'
import glob, os, re, subprocess, sys
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
ec = sys.argv[1]
hf = Counter()
try:
  from huggingface_hub import HfApi
  api = HfApi()
  for s in sorted(x.split("/")[-1][:-7] for x in glob.glob(f"{ec}/*-form20") if not x.endswith("template.ec-form20")):
    p = f"govdocs/{s}/form20/build_doc_/{s}_build_doc__files.txt"
    try:
      hf[s] = sum(1 for _ in open(api.hf_hub_download("Orgpedia/ec-form20", p, repo_type="dataset")))
    except Exception:
      pass
except Exception as e:
  print("Hugging Face not asked:", e)
def git(s):
  r = f"{ec}/{s}-form20"
  run = lambda *a: subprocess.run(["git", "-C", r, *a], capture_output=True, text=True, env={**os.environ, "GIT_TERMINAL_PROMPT": "0"})
  if not os.path.isdir(f"{r}/.git"): return "no git yet"
  n = len(run("status", "--porcelain").stdout.splitlines())
  if run("remote", "get-url", "origin").returncode: return f"not on GitHub, {n} changes"
  far = run("ls-remote", "origin", "HEAD").stdout.split("\t")[0]
  return ("up to date" if far and far == run("rev-parse", "HEAD").stdout.strip() else "behind") + (f", {n} changes" if n else "")
rows = []
for d in sorted(glob.glob(f"{ec}/*-form20/flow/form20/build_doc_/output")):
  s = d.split("/")[-5][:-7]
  st = Counter(m.group(1) for p in glob.glob(d + "/*.status.json") if (m := re.search(r'"status": "(\w+)"', open(p, encoding="utf-8").read())))
  if st: rows.append((s, st["done"], st["waiting"] + st["failed"], len(glob.glob(f"{ec}/{s}-form20/csv/*/*.csv"))))
with ThreadPoolExecutor(8) as ex: g = list(ex.map(git, [r[0] for r in rows]))
print(f"{'state':6}{'read':>7}{'not yet':>9}{'on HF':>7}{'CSVs':>6}  GitHub")
for (s, n, w, c), x in zip(rows, g): print(f"{s:6}{n:7}{w:9}{hf[s]:7}{c:6}  {x}")
print(f"{'all':6}{sum(r[1] for r in rows):7}{sum(r[2] for r in rows):9}{sum(hf.values()):7}{sum(r[3] for r in rows):6}")
P
  exit
fi

[ "$what" = data ] || [ "$what" = try ] || [ "$what" = lay ] || { sed -n 2,17p "$0" | sed 's/^# \{0,1\}//'; exit 1; }
if [ "$what" = data ] && [ -z "${HF_TOKEN:-}" ] && [ -z "${ASKED:-}" ]; then
  ASKED=1 exec uv run --no-project --env-file "$EC/mh-form20/.env" -- "$self" data "$@"
fi
if [ "$what" = data ]; then
  [ -n "${HF_TOKEN:-}" ] || HF_TOKEN="$(hf auth token 2>/dev/null | tail -1)"
  [ -n "${HF_TOKEN:-}" ] || { echo "no HF_TOKEN in mh-form20/.env, and no hf auth login"; exit 1; }
  export HF_TOKEN
  if [ -n "${NEW:-}" ] && ! command -v gh >/dev/null; then echo "NEW=$NEW needs GitHub's gh: brew install gh && gh auth login"; exit 1; fi
fi
reading() {  # is this state among the ones a run going on has still to read?
  local L k
  for L in "$WORK"/plan/[0-9]*; do
    [ -s "$L/lock" ] && kill -0 "$(cat "$L/lock")" 2>/dev/null || continue
    for k in text ocr; do grep -q "^$1	" "$L/$k.tsv" 2>/dev/null && [ ! -f "$L/done/$k.$1" ] && return 0; done
  done
  [ "$1" = mh ] && pgrep -f "docflow run" >/dev/null 2>&1
}
setup
states="$*"; [ -n "$states" ] || states=$(for d in "$EC"/*-form20; do s=$(basename "$d"); s=${s%-form20}
  [ "$s" = template.ec ] || { [ -f "$d/state.yml" ] && echo "$s"; }; done)
ok=""; no=""; later=""; cur=""
free() { [ -n "$cur" ] && rm -rf "$WORK/checkin/busy.$cur"; cur=""; }
trap 'free' EXIT; trap 'exit 130' INT TERM
one() {
  local s=$1 r="$EC/$1-form20" t="$EC/$1-form20/flow/form20/build_doc_" log="$WORK/checkin/$1.log" made="$WORK/checkin/rendered.$1" big
  mk() { make -C "$r" run=env IMP="env ecform20" "$@" >> "$log" 2>&1; }
  mkdir -p "$r/LFS/ec-form20"; [ ! -f "$t/src/flow.yml" ] || mkdir -p "$t/logs"
  # the template as it is here, committed or not, rendered for this state, then put in (ecform20 layout)
  rm -rf "$made"; copier copy -q --trust --defaults --vcs-ref HEAD --data "state=$s" "$TEMPLATE" "$made" >> "$log" 2>&1 \
    && ( cd "$r" && ecform20 layout --rendered "$made" ) >> "$log" 2>&1 || { echo "    layout failed: $log"; return 1; }
  rm -rf "$made"
  if [ -f "$t/src/flow.yml" ]; then large "$s" || return 1; else echo "    no Form read yet: its records and code only"; fi
  [ "$what" = lay ] && return 0
  small "$s"
}
large() {  # state: the sources, GovDoc files and answers packed (data: sent to Hugging Face), and the CSVs
  mk pdfinfo || { echo "    pdfinfo failed: $log"; return 1; }
  mk export && mk report || { echo "    export failed: $log"; return 1; }
  mkdir -p "$r/LFS/ec-form20/infos" && rm -rf "$r/LFS/ec-form20/infos/$s" && cp -R "$r/import/infos/$s" "$r/LFS/ec-form20/infos/"
  if [ "$what" = data ]; then mk push_hf && echo "    on Hugging Face"; else ( cd "$r" && ecform20 push ) >> "$log" 2>&1; fi \
    || { echo "    Hugging Face failed: $log"; return 1; }
  ( cd "$r" && ecform20 csv ) >> "$log" 2>&1 && echo "    CSVs: $(ls "$r"/csv/*/*.csv 2>/dev/null | wc -l | tr -d ' ') files" || { echo "    CSVs failed: $log"; return 1; }
  mk status || true
}
small() {  # state: committed, and with data on GitHub
  [ -d "$r/.git" ] || git -C "$r" init -q -b main
  big=$(cd "$r" && git ls-files -co --exclude-standard | while read -r f; do [ -f "$f" ] && [ ! -L "$f" ] && find "$f" -size +50M; done)
  [ -z "$big" ] || { echo "    not committed, over 50 MB: $big"; return 1; }
  commit "$r" "$s-form20: Form 20s read to $(date '+%B %-d, %Y')" || return 1
  [ "$what" = data ] || return 0
  if [ -n "${NEW:-}" ]; then
    gh repo view "orgpedia/$s-form20" >/dev/null 2>&1 || gh repo create "orgpedia/$s-form20" "--$NEW" >> "$log" 2>&1 || { echo "    GitHub: no repository made: $log"; return 1; }
    git -C "$r" remote get-url origin >/dev/null 2>&1 || git -C "$r" remote add origin "https://github.com/orgpedia/$s-form20.git"
  elif ! git -C "$r" remote get-url origin >/dev/null 2>&1; then
    echo "    no repository on GitHub yet: committed here only (NEW=public makes one)"; return 0
  fi
  git -C "$r" push -q -u origin HEAD >> "$log" 2>&1 && echo "    on GitHub" || { echo "    not pushed to GitHub: $log"; return 1; }
}
for s in $states; do
  [ -f "$EC/$s-form20/state.yml" ] || { echo "$s: no $EC/$s-form20"; continue; }
  if reading "$s"; then later="$later $s"; continue; fi
  mkdir -p "$WORK/checkin/busy.$s"; echo $$ > "$WORK/checkin/busy.$s/pid"; cur=$s
  say "$s: $(ls "$EC/$s-form20/flow/form20/build_doc_/output" 2>/dev/null | grep -c 'status.json') Forms"
  if one "$s"; then ok="$ok $s"; else no="$no $s"; fi
  free
done
say "done:${ok:- none}"; [ -z "$later" ] || echo "their scans being read now, for the next time:$later"; [ -z "$no" ] || echo "to look at:$no"
