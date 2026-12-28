#!/bin/bash
# IndicOCR's cost since December 26, 2026, every state's: scripts/run/spent.sh; scripts/run/spent.sh left: what is left of BUDGET (no BUDGET: 15 a batch)
. "$(cd "$(dirname "$0")" && pwd)/../env.sh"
"${PY:-$( "$VENV/bin/python" -c 1 2>/dev/null && echo "$VENV/bin/python" || echo python3)}" - "${1:-}" <<'P'
import glob, json, os, sys
s = sum(x.get("cost") or 0 for p in glob.glob(os.environ["EC"] + "/*-form20/flow/form20/build_doc_/batches.json") for x in json.load(open(p))
        if x["sent_at"] >= "2026-12-26")
b = float(os.environ.get("BUDGET") or 0)
print(f"{min(15, max(0, b - s)) if b else 15:.2f}" if sys.argv[1] == "left" else f"spent since December 26: ${s:.2f}" + (f" of ${b:.0f}" if b else ""))
P
