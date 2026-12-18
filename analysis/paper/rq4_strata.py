"""RQ4 stratified analysis (observational): does the effect of one repair step depend on whether the code
before it already ran and failed for semantic reasons?
Unit = one repair step (round n -> n+1) of a run. Round n is "semantic" when every non-passing item of round n
is a semantic failure (failtypes.item_type), else "error". Outcome: change in passed items, and whether any
previously failing item now passes. CIs by bootstrap over runs (steps of one run are not independent).
For L3 also: share of failing items whose KG evidence recorded executed code (rounds/NN/kg/evidence.json).
Usage: python rq4_strata.py <kg_outdir> <out_dir>"""
import csv, glob, json, os, random, statistics as st, sys
sys.path.insert(0, os.path.dirname(__file__))
from failtypes import item_type
random.seed(20261216); B = 10000
KG, OUT = sys.argv[1:3]
steps = []   # dict(level, run, stratum, delta, improved, kg_exec_share)
for run in sorted(glob.glob(os.path.join(KG, "*-fb[23]-iter-*"))):
    if not os.path.exists(os.path.join(run, "usage.json")): continue
    level = 3 if "-fb3-" in run else 2
    rds = sorted(glob.glob(os.path.join(run, "rounds", "[0-9][0-9]")))
    res = [json.load(open(os.path.join(r, "result.json"))) for r in rds]
    for n in range(len(res) - 1):
        a, b = res[n], res[n + 1]
        failing = [m for m, it in a["items"].items() if it["status"] != "pass"]
        if not failing: continue
        types = {item_type(a["items"][m]) for m in failing}
        stratum = "semantic" if types == {"semantic"} else "error"
        improved = any(b["items"].get(m, {}).get("status") == "pass" for m in failing)
        kg_share = ""
        ev = os.path.join(rds[n], "kg", "evidence.json")
        if level == 3 and os.path.exists(ev):
            blocks = json.load(open(ev))["failing"]
            if blocks: kg_share = sum(1 for x in blocks if x["executed"]) / len(blocks)
        steps.append(dict(level=level, run=os.path.basename(run), stratum=stratum,
                          delta=b["passed"] - a["passed"], improved=int(improved), kg_exec_share=kg_share))
os.makedirs(OUT, exist_ok=True)
with open(os.path.join(OUT, "rq4_steps.csv"), "w", newline="") as f:
    w = csv.DictWriter(f, fieldnames=["level", "run", "stratum", "delta", "improved", "kg_exec_share"]); w.writeheader(); w.writerows(steps)
def run_boot(sel, key):
    by = {}
    for s in sel: by.setdefault(s["run"], []).append(s[key])
    runs = list(by)
    if not runs: return None, None, None
    mean = st.mean(v for r in runs for v in by[r])
    vals = []
    for _ in range(B):
        pick = random.choices(runs, k=len(runs)); vv = [v for r in pick for v in by[r]]
        vals.append(st.mean(vv))
    vals.sort(); return mean, vals[int(.025*B)], vals[int(.975*B)]
rows = []
for stratum in ["semantic", "error"]:
    for level in [2, 3]:
        sel = [s for s in steps if s["level"] == level and s["stratum"] == stratum]
        m1, l1, h1 = run_boot(sel, "improved"); m2, l2, h2 = run_boot(sel, "delta")
        ks = [s["kg_exec_share"] for s in sel if s["kg_exec_share"] != ""]
        rows.append(dict(stratum=stratum, level=level, steps=len(sel), runs=len({s["run"] for s in sel}),
                         improved_rate=None if m1 is None else round(m1, 3), improved_ci=None if m1 is None else f"{l1:.3f}-{h1:.3f}",
                         mean_delta=None if m2 is None else round(m2, 2), delta_ci=None if m2 is None else f"{l2:.2f}-{h2:.2f}",
                         kg_exec_share=round(st.mean(ks), 3) if ks else ""))
with open(os.path.join(OUT, "rq4_strata.csv"), "w", newline="") as f:
    w = csv.DictWriter(f, fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)
for r in rows: print(r)
