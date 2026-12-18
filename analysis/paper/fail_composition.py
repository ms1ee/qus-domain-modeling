"""Failure composition at L0: Claude runs (Runner M, case-level classifier) and local models
(Runner C summary failure_counts at feedback level 0; their categories, counting unit not verified).
Usage: python fail_composition.py <repo_root> <runnerC prd_model_level_summary.csv> <out_dir>"""
import csv, glob, json, os, sys, collections
sys.path.insert(0, os.path.dirname(__file__))
from failtypes import item_type
root, csvC, out = sys.argv[1:4]
rows = []
for model in ["Claude-Haiku-5.5", "Claude-Sonnet-5.5", "Claude-Opus-5.5"]:
    c = collections.Counter(); items = 0
    for f in glob.glob(os.path.join(root, f"output/{model}/*-1127/*/result.json")):
        d = json.load(open(f))
        for it in d["items"].values():
            items += 1
            if it["status"] != "pass": c[item_type(it)] += 1
    n = sum(c.values())
    rows.append(dict(runner="M", model=model, unit="test item", scored=items, failing=n,
                     **{k: round(c[k] / n, 3) for k in ["semantic", "runtime", "load", "timeout"]}))
mapC = {"assertion_failure": "semantic", "runtime_error": "runtime", "import_error": "load", "syntax_error": "load",
        "collection_error": "load", "timeout": "timeout"}
aggC = collections.defaultdict(collections.Counter)
for r in csv.DictReader(open(csvC)):
    if r["feedback_level"] != "0": continue
    for k, v in json.loads(r["failure_counts"]).items():
        aggC[r["model"]][mapC.get(k, "runtime")] += v
for model, c in aggC.items():
    n = sum(c.values())
    rows.append(dict(runner="C", model=model, unit="runner C failure count", scored="", failing=n,
                     **{k: round(c[k] / n, 3) for k in ["semantic", "runtime", "load", "timeout"]}))
with open(os.path.join(out, "fail_composition.csv"), "w", newline="") as f:
    w = csv.DictWriter(f, fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)
for r in rows: print(r)
