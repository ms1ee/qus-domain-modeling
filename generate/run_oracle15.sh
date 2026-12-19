#!/usr/bin/env bash
# Location oracle (fb2o, oracle-loc-draft-v1) on the 15 tasks, both pipelines, 5 runs, compared with haiku-1210 L2
# and kg15 L3. Direct runs of all given tasks are queued before any modeling run, so that if the API credit runs
# out, the direct comparison is complete first.
# Usage: generate/run_oracle15.sh <outdir> <iters> <jobs> <task...>   e.g. generate/run_oracle15.sh oracle15-1219 5 8 4 6 7
set -u
OUT=${1:?outdir}; ITERS=${2:?iters}; JOBS=${3:?jobs}; shift 3; TASKS="$*"; MODEL=Claude-Haiku-5.5
cd "$(dirname "$0")/.."
if [ -n "$(git status --porcelain -- generate provenance)" ]; then
  echo "generate/ or provenance/ has uncommitted changes: commit first (gen.config records only the commit hash)"; exit 1
fi
python -c "import numpy, pandas, matplotlib, openpyxl, scipy" 2>/dev/null || {
  echo "missing test packages: pip install numpy pandas matplotlib openpyxl scipy (in this venv)"; exit 1; }
mkdir -p "output/$MODEL/$OUT/logs"
for pipe in "" "--modeling"; do
  for task in $TASKS; do
    for prd in complete_defect consistent_defect unambiguous_defect; do
      log="output/$MODEL/$OUT/logs/$task-$prd-fb2o${pipe:+-modeling}.log"
      echo "python generate/generate.py $MODEL $task $prd $ITERS $OUT --feedback 2 --max-repairs 5 --oracle-loc $pipe > $log 2>&1"
    done
  done
done | xargs -P "$JOBS" -I{} sh -c '{}'
python - "$MODEL" "$OUT" <<'PY'
import glob, json, os, sys
runs = sorted(glob.glob(f"output/{sys.argv[1]}/{sys.argv[2]}/*-iter-*"))
done = [r for r in runs if os.path.exists(r + "/usage.json")]
oracle = sum(1 for r in done for x in json.load(open(r + "/usage.json")).get("repairs", [])
             if (x.get("oracle_loc") or {}).get("lines", 0) > 0)
print(f"runs {len(runs)}, finished {len(done)}, unfinished {len(runs) - len(done)}, rounds with oracle lines {oracle}")
PY
