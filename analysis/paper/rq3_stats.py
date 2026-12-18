"""RQ3: localization metrics with cluster bootstrap over defect PRDs (task x defect), the unit that is
not independent across models/pipelines. Paired differences vs lexical."""
import csv, random, statistics as st, sys
random.seed(20261216); B = 10000
S = sys.argv[1]
rows = [r for r in csv.DictReader(open(f"{S}/metrics_provenance_cov.csv")) if r["gold"] == "detectable" and r["hit@1"] != ""]
line = [r for r in csv.DictReader(open(f"{S}/metrics_provenance_line.csv")) if r["gold"] == "detectable" and r["method"] == "ochiai" and r["hit@1"] != ""]
for r in line: r["method"] = "ochiai_line"
rows += line
metrics = ["hit@1", "hit@3", "hit@5", "hit@10", "mrr"]
cond = lambda r: (r["task"], r["defect"], r["model"], r["pipeline"])
by = {}
for r in rows:
    by.setdefault(r["method"], {})[cond(r)] = r
methods = ["ochiai", "graph_only", "lexical", "hybrid_rrf", "ochiai_line"]
common = set.intersection(*[set(by[m]) for m in methods])
clusters = {}
for c in common:
    clusters.setdefault((c[0], c[1]), []).append(c)
keys = sorted(clusters)
def stat(m, met, conds): return st.mean(float(by[m][c][met]) for c in conds)
def cboot(fn):
    vals = []
    for _ in range(B):
        pick = random.choices(keys, k=len(keys)); conds = [c for k in pick for c in clusters[k]]
        vals.append(fn(conds))
    vals.sort(); return vals[int(.025*B)], vals[int(.975*B)]
allc = [c for k in keys for c in clusters[k]]
print(f"conditions {len(allc)}, clusters (defect PRDs) {len(keys)}")
out = []
for m in methods:
    for met in metrics:
        lo, hi = cboot(lambda cs: stat(m, met, cs))
        d = dict(method=m, metric=met, mean=round(stat(m, met, allc), 3), ci_lo=round(lo, 3), ci_hi=round(hi, 3))
        if m != "lexical":
            dl, dh = cboot(lambda cs: stat(m, met, cs) - stat("lexical", met, cs))
            d.update(diff_vs_lexical=round(stat(m, met, allc) - stat("lexical", met, allc), 3), diff_lo=round(dl, 3), diff_hi=round(dh, 3))
        out.append(d)
fields = ["method", "metric", "mean", "ci_lo", "ci_hi", "diff_vs_lexical", "diff_lo", "diff_hi"]
with open(f"{S}/rq3_stats.csv", "w", newline="") as f:
    w = csv.DictWriter(f, fieldnames=fields); w.writeheader(); w.writerows(out)
for d in out:
    if d["metric"] in ("hit@1", "hit@5", "mrr"): print(d)
