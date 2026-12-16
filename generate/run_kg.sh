#!/usr/bin/env bash
# Level 2 vs level 3 (= level 2 + KG) repair loops on the same conditions and code version.
# Usage: generate/run_kg.sh <outdir> [iters] [jobs]      e.g. generate/run_kg.sh kg-1216 10 8
# Scope A: 29 (complete, consistent, unambiguous) + 44 complete, direct and modeling.
# Finished runs are skipped (usage.json), so the script can be re-run after an interruption.
set -u
OUT=${1:?outdir}; ITERS=${2:-10}; JOBS=${3:-8}; MODEL=Claude-Haiku-5.5
cd "$(dirname "$0")/.."
if [ -n "$(git status --porcelain -- generate provenance)" ]; then
  echo "generate/ or provenance/ has uncommitted changes: commit first (gen.config records only the commit hash)"; exit 1
fi
jobs_list() {
  for fb in 2 3; do
    for tp in "29 complete_defect" "29 consistent_defect" "29 unambiguous_defect" "44 complete_defect"; do
      for pipe in "" "--modeling"; do
        echo "$tp $fb $pipe"
      done
    done
  done
}
mkdir -p "output/$MODEL/$OUT/logs"
jobs_list | while read -r task prd fb pipe; do
  log="output/$MODEL/$OUT/logs/$task-$prd-fb$fb${pipe:+-modeling}.log"
  echo "python generate/generate.py $MODEL $task $prd $ITERS $OUT --feedback $fb --max-repairs 5 $pipe > $log 2>&1"
done | xargs -P "$JOBS" -I{} sh -c '{}'
python - "$MODEL" "$OUT" <<'PY'
import glob, json, os, sys
runs = sorted(glob.glob(f"output/{sys.argv[1]}/{sys.argv[2]}/*-fb[23]-iter-*"))
done = [r for r in runs if os.path.exists(r + "/usage.json")]
kg_fail = 0
for r in done:
    u = json.load(open(r + "/usage.json"))
    kg_fail += sum(1 for x in u.get("repairs", []) if x.get("kg") and not x["kg"].get("ok"))
print(f"runs {len(runs)}, finished {len(done)}, unfinished {len(runs) - len(done)}, KG failures in rounds {kg_fail}")
PY
