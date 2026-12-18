#!/usr/bin/env bash
# Level 3 (L2 + KG evidence, kgonly-v1.1) on the 15 tasks of haiku-1210, to compare with its L2 runs.
# Usage: generate/run_kg15.sh <outdir> <iters> <jobs> <task> [task ...]
#   e.g. generate/run_kg15.sh kg15-1218 5 8 4 6 7 11 12 18 21 23
# Defective PRDs only (complete, consistent, unambiguous), direct and modeling, max 5 repairs.
# Finished runs are skipped (usage.json), so the script can be re-run after an interruption.
set -u
OUT=${1:?outdir}; ITERS=${2:?iters}; JOBS=${3:?jobs}; shift 3; TASKS="$*"; MODEL=Claude-Haiku-5.5
[ -n "$TASKS" ] || { echo "give at least one task"; exit 1; }
cd "$(dirname "$0")/.."
if [ -n "$(git status --porcelain -- generate provenance)" ]; then
  echo "generate/ or provenance/ has uncommitted changes: commit first (gen.config records only the commit hash)"; exit 1
fi
# the fixed tests of several tasks import these packages; without them every item errors from round 0
python -c "import numpy, pandas, matplotlib, openpyxl, scipy" 2>/dev/null || {
  echo "missing test packages: pip install numpy pandas matplotlib openpyxl scipy (in this venv)"; exit 1; }
mkdir -p "output/$MODEL/$OUT/logs"
for task in $TASKS; do
  for prd in complete_defect consistent_defect unambiguous_defect; do
    for pipe in "" "--modeling"; do
      log="output/$MODEL/$OUT/logs/$task-$prd-fb3${pipe:+-modeling}.log"
      echo "python generate/generate.py $MODEL $task $prd $ITERS $OUT --feedback 3 --max-repairs 5 $pipe > $log 2>&1"
    done
  done
done | xargs -P "$JOBS" -I{} sh -c '{}'
python - "$MODEL" "$OUT" <<'PY'
import glob, json, os, sys
runs = sorted(glob.glob(f"output/{sys.argv[1]}/{sys.argv[2]}/*-fb3-iter-*"))
done = [r for r in runs if os.path.exists(r + "/usage.json")]
kg_fail = sum(1 for r in done for x in json.load(open(r + "/usage.json")).get("repairs", [])
              if x.get("kg") and not x["kg"].get("ok"))
print(f"runs {len(runs)}, finished {len(done)}, unfinished {len(runs) - len(done)}, KG failures in rounds {kg_fail}")
PY
