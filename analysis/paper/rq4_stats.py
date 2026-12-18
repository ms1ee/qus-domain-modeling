"""RQ4: L2 vs L3-kgonly from a kg run folder (e.g. output/Claude-Haiku-5.5/kg-1216).
Usage: python rq4_stats.py <kg_outdir> <l0_outdir (haiku-1127)> <out_dir>
Per condition (task, prd, pipeline): n, initial and final pass rate for L2 and L3, final diff (L3-L2) with
bootstrap 95% CI, Mann-Whitney U p (two-sided), Cliff's delta, recovery rate vs Haiku L0
(only when vanilla L0 - defect L0 >= 10 %p), KG failure rounds. Pooled row: cluster bootstrap over defect PRDs.
Unfinished runs (no usage.json) are counted, not dropped silently."""
import glob, json, os, random, statistics as st, sys, csv
from scipy.stats import mannwhitneyu
random.seed(20261216); B = 10000
KG, L0, OUT = sys.argv[1:4]
MIN_DROP = 0.10

def rate(p, t): return p / t if t else 0.0
def load(level):
    runs, unfinished = {}, {}
    for d in glob.glob(os.path.join(KG, f"*-fb{level}-iter-*")):
        name = os.path.basename(d); task, rest = name.split("-", 1)
        prd = rest.split("-")[0]; pipe = rest.split("-")[1]
        key = (task, prd, pipe)
        if not os.path.exists(os.path.join(d, "usage.json")):
            unfinished[key] = unfinished.get(key, 0) + 1; continue
        r = json.load(open(os.path.join(d, "result.json"))); u = json.load(open(os.path.join(d, "usage.json")))
        rounds = r.get("rounds") or []
        tot = r["total"]
        first = rate(rounds[0], tot) if rounds else rate(r.get("initial_passed", r["passed"]), tot)
        kgfail = sum(1 for x in u.get("repairs", []) if x.get("kg") and not x["kg"].get("ok"))
        runs.setdefault(key, []).append(dict(first=first, final=rate(r["passed"], tot), rounds=len(rounds), kgfail=kgfail))
    return runs, unfinished
l2, u2 = load(2); l3, u3 = load(3)
l0 = {}
for f in glob.glob(os.path.join(L0, "*", "result.json")):
    d = json.load(open(f)); l0.setdefault((d["task"], d["prd"], d["pipeline"]), []).append(rate(d["passed"], d["total"]))
def boot_diff(a, b):
    v = sorted(st.mean(random.choices(a, k=len(a))) - st.mean(random.choices(b, k=len(b))) for _ in range(B))
    return v[int(.025*B)], v[int(.975*B)]
def cliffs(a, b):
    return (sum(x > y for x in a for y in b) - sum(x < y for x in a for y in b)) / (len(a)*len(b))
def recovery(final, key):
    van = l0.get((key[0], "vanilla", key[2])); dfl = l0.get(key)
    if not van or not dfl: return None
    drop = st.mean(van) - st.mean(dfl)
    return None if drop < MIN_DROP else (final - st.mean(dfl)) / drop
rows = []
for key in sorted(set(l2) | set(l3)):
    a = [x["final"] for x in l3.get(key, [])]; b = [x["final"] for x in l2.get(key, [])]
    row = dict(task=key[0], prd=key[1], pipeline=key[2], n_l2=len(b), n_l3=len(a),
               unfinished_l2=u2.get(key, 0), unfinished_l3=u3.get(key, 0),
               l0_defect=round(st.mean(l0[key])*100, 1) if key in l0 else "",
               l2_first=round(st.mean(x["first"] for x in l2[key])*100, 1) if b else "",
               l2_final=round(st.mean(b)*100, 1) if b else "",
               l3_first=round(st.mean(x["first"] for x in l3[key])*100, 1) if a else "",
               l3_final=round(st.mean(a)*100, 1) if a else "",
               kg_fail_rounds=sum(x["kgfail"] for x in l3.get(key, [])))
    if a and b:
        lo, hi = boot_diff(a, b)
        p = mannwhitneyu(a, b, alternative="two-sided").pvalue if len(set(a + b)) > 1 else 1.0
        r2, r3 = recovery(st.mean(b), key), recovery(st.mean(a), key)
        row.update(diff=round((st.mean(a)-st.mean(b))*100, 1), ci_lo=round(lo*100, 1), ci_hi=round(hi*100, 1),
                   mw_p=round(p, 4), cliffs_delta=round(cliffs(a, b), 2),
                   recovery_l2="" if r2 is None else round(r2, 2), recovery_l3="" if r3 is None else round(r3, 2))
    rows.append(row)
# pooled over conditions, cluster bootstrap over defect PRDs (task, prd)
paired = [k for k in l2 if k in l3]
if paired:
    clusters = {}
    for k in paired: clusters.setdefault((k[0], k[1]), []).append(k)
    ck = sorted(clusters)
    def pooled_diff(keys): return st.mean(st.mean(x["final"] for x in l3[k]) - st.mean(x["final"] for x in l2[k]) for k in keys)
    vals = sorted(pooled_diff([k for c in random.choices(ck, k=len(ck)) for k in clusters[c]]) for _ in range(B))
    rows.append(dict(task="pooled", prd=f"{len(ck)} defect PRDs", pipeline=f"{len(paired)} conditions",
                     diff=round(pooled_diff(paired)*100, 1), ci_lo=round(vals[int(.025*B)]*100, 1), ci_hi=round(vals[int(.975*B)]*100, 1)))
fields = ["task", "prd", "pipeline", "n_l2", "n_l3", "unfinished_l2", "unfinished_l3", "l0_defect", "l2_first", "l2_final",
          "l3_first", "l3_final", "diff", "ci_lo", "ci_hi", "mw_p", "cliffs_delta", "recovery_l2", "recovery_l3", "kg_fail_rounds"]
os.makedirs(OUT, exist_ok=True)
with open(os.path.join(OUT, "rq4_stats.csv"), "w", newline="") as f:
    w = csv.DictWriter(f, fieldnames=fields); w.writeheader(); w.writerows(rows)
for r in rows: print(r)
