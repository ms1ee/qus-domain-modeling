#!/usr/bin/env bash
# Pilot (2026-12-18): location oracle (fb2o) and clarification channel (fb2c) on top of level 2, direct pipeline.
# Compared with haiku-1210 L2 and kg15 L3 on the same tasks. Tasks: the four with the most failures left after
# L2 direct in haiku-1210 (21, 29, 12, 23). Vanilla PRDs with fb2c count false alarms.
# Usage: generate/run_pilot.sh <outdir> [iters] [jobs]     e.g. generate/run_pilot.sh pilot-1218 5 8
set -u
OUT=${1:?outdir}; ITERS=${2:-5}; JOBS=${3:-8}; MODEL=Claude-Haiku-5.5
TASKS="21 29 12 23"
cd "$(dirname "$0")/.."
if [ -n "$(git status --porcelain -- generate provenance)" ]; then
  echo "generate/ or provenance/ has uncommitted changes: commit first (gen.config records only the commit hash)"; exit 1
fi
python -c "import numpy, pandas, matplotlib, openpyxl, scipy" 2>/dev/null || {
  echo "missing test packages: pip install numpy pandas matplotlib openpyxl scipy (in this venv)"; exit 1; }
mkdir -p "output/$MODEL/$OUT/logs"
for t in $TASKS; do
  for prd in complete_defect consistent_defect unambiguous_defect; do
    echo "$t $prd --oracle-loc o"; echo "$t $prd --clarify c"
  done
  echo "$t vanilla --clarify c"
done | while read -r t prd flag tag; do
  echo "python generate/generate.py $MODEL $t $prd $ITERS $OUT --feedback 2 --max-repairs 5 $flag > output/$MODEL/$OUT/logs/$t-$prd-fb2$tag.log 2>&1"
done | xargs -P "$JOBS" -I{} sh -c '{}'
python - "$MODEL" "$OUT" <<'PY'
import glob, json, os, sys
runs = sorted(glob.glob(f"output/{sys.argv[1]}/{sys.argv[2]}/*-iter-*"))
done = [r for r in runs if os.path.exists(r + "/usage.json")]
asked = matched = oracle_rounds = 0
for r in done:
    for x in json.load(open(r + "/usage.json")).get("repairs", []):
        c = x.get("clarify") or {}
        asked += c.get("asked", 0) > 0; matched += any(c.get("matched") or [])
        oracle_rounds += (x.get("oracle_loc") or {}).get("lines", 0) > 0
print(f"runs {len(runs)}, finished {len(done)}, unfinished {len(runs) - len(done)}, "
      f"rounds with a question {asked} (matched {matched}), rounds with oracle lines {oracle_rounds}")
PY
