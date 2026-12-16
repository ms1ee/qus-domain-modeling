#!/usr/bin/env bash
# Clarification channel (--clarify) on top of level 2 and level 3-kgonly. Compared with kg-1216 (same commit line,
# no clarification) this gives a 2 x 2 design: KG evidence x clarification channel.
# Usage: generate/run_clarify.sh <outdir> [iters] [jobs] [vanilla_iters]   e.g. generate/run_clarify.sh clar-1217 10 8 5
# Defect PRDs: 29 (complete, consistent, unambiguous) + 44 complete. Vanilla PRDs of 29 and 44: false alarms.
set -u
OUT=${1:?outdir}; ITERS=${2:-10}; JOBS=${3:-8}; VITERS=${4:-5}; MODEL=Claude-Haiku-5.5
cd "$(dirname "$0")/.."
if [ -n "$(git status --porcelain -- generate provenance)" ]; then
  echo "generate/ or provenance/ has uncommitted changes: commit first (gen.config records only the commit hash)"; exit 1
fi
jobs_list() {
  for fb in 2 3; do
    for tp in "29 complete_defect" "29 consistent_defect" "29 unambiguous_defect" "44 complete_defect"; do
      for pipe in "" "--modeling"; do echo "$tp $fb $ITERS $pipe"; done
    done
    for tp in "29 vanilla" "44 vanilla"; do
      for pipe in "" "--modeling"; do echo "$tp $fb $VITERS $pipe"; done
    done
  done
}
mkdir -p "output/$MODEL/$OUT/logs"
jobs_list | while read -r task prd fb n pipe; do
  log="output/$MODEL/$OUT/logs/$task-$prd-fb${fb}c${pipe:+-modeling}.log"
  echo "python generate/generate.py $MODEL $task $prd $n $OUT --feedback $fb --max-repairs 5 --clarify $pipe > $log 2>&1"
done | xargs -P "$JOBS" -I{} sh -c '{}'
python - "$MODEL" "$OUT" <<'PY'
import glob, json, os, sys
runs = sorted(glob.glob(f"output/{sys.argv[1]}/{sys.argv[2]}/*-fb[23]c-iter-*"))
done = [r for r in runs if os.path.exists(r + "/usage.json")]
kg_fail = asked = matched = 0
for r in done:
    u = json.load(open(r + "/usage.json"))
    for x in u.get("repairs", []):
        kg_fail += bool(x.get("kg") and not x["kg"].get("ok"))
        c = x.get("clarify") or {}
        asked += c.get("asked", 0); matched += sum(1 for m in c.get("matched", []) if m)
print(f"runs {len(runs)}, finished {len(done)}, unfinished {len(runs) - len(done)}, KG failures in rounds {kg_fail}, "
      f"questions asked {asked}, matched to an edit {matched}")
PY
