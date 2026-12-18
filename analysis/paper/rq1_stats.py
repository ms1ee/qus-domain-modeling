"""RQ1 statistics from the L0 runs (output/*/*-1127). Run from the repo root.
Outputs: rq1_cells.csv (per model x task x prd x pipeline), rq1_drops.csv (defect - vanilla), target_hits.txt"""
import glob, json, os, random, sys, csv, statistics as st
random.seed(20261216)
B = 10000
OUT = sys.argv[1]
runs = {}
for f in glob.glob("output/Claude-*-5.5/*-1127/*/result.json"):
    d = json.load(open(f)); model = f.split("/")[1]
    key = (model, d["task"], d["prd"], d["pipeline"])
    runs.setdefault(key, []).append(d)

def rate(d): return d["passed"] / d["total"] if d["total"] else 0.0
def boot_mean(x):
    m = [st.mean(random.choices(x, k=len(x))) for _ in range(B)]; m.sort()
    return m[int(.025*B)], m[int(.975*B)]
def boot_diff(a, b):
    m = [st.mean(random.choices(a, k=len(a))) - st.mean(random.choices(b, k=len(b))) for _ in range(B)]; m.sort()
    return m[int(.025*B)], m[int(.975*B)]
def cliffs(a, b):
    gt = sum(1 for x in a for y in b if x > y); lt = sum(1 for x in a for y in b if x < y)
    return (gt - lt) / (len(a) * len(b))

cells = []
for k in sorted(runs):
    x = [rate(d) for d in runs[k]]; lo, hi = boot_mean(x)
    cells.append(dict(model=k[0], task=k[1], prd=k[2], pipeline=k[3], n=len(x), mean=round(st.mean(x)*100, 1),
                      ci_lo=round(lo*100, 1), ci_hi=round(hi*100, 1)))
with open(os.path.join(OUT, "rq1_cells.csv"), "w", newline="") as f:
    w = csv.DictWriter(f, fieldnames=list(cells[0])); w.writeheader(); w.writerows(cells)

drops = []
models = sorted({k[0] for k in runs}) + ["pooled"]
for task in ["37", "44", "29"]:
    for prd in ["complete_defect", "consistent_defect", "unambiguous_defect"]:
        for pipe in ["direct", "modeling", "both"]:
            for model in models:
                def sel(p):
                    return [rate(d) for k, v in runs.items() for d in v
                            if k[1] == task and k[2] == p and (pipe == "both" or k[3] == pipe)
                            and (model == "pooled" or k[0] == model)]
                v, dft = sel("vanilla"), sel(prd)
                if not v or not dft: continue
                lo, hi = boot_diff(dft, v)
                drops.append(dict(task=task, prd=prd, pipeline=pipe, model=model, n_v=len(v), n_d=len(dft),
                                  vanilla=round(st.mean(v)*100, 1), defect=round(st.mean(dft)*100, 1),
                                  diff=round((st.mean(dft)-st.mean(v))*100, 1), ci_lo=round(lo*100, 1), ci_hi=round(hi*100, 1),
                                  cliffs_delta=round(cliffs(dft, v), 2)))
with open(os.path.join(OUT, "rq1_drops.csv"), "w", newline="") as f:
    w = csv.DictWriter(f, fieldnames=list(drops[0])); w.writeheader(); w.writerows(drops)

# target hits: an item "dropped" = pass rate at least 20 %p below vanilla, pooled over 3 models x 2 pipelines
lines = []; tot_t = hit_t = 0; tot_drop = drop_on_target = 0
for task in ["37", "44", "29"]:
    def item_rate(prd):
        c = {}
        for k, v in runs.items():
            if k[1] != task or k[2] != prd: continue
            for d in v:
                for m, it in d["items"].items():
                    c.setdefault(m, []).append(it["status"] == "pass")
        return {m: sum(x)/len(x) for m, x in c.items()}, len([d for k, v in runs.items() if k[1]==task and k[2]==prd for d in v])
    van, nv = item_rate("vanilla")
    for prd in ["complete", "consistent", "unambiguous"]:
        log = json.load(open(f"benchmark/{task}/{prd}_defect_log.json"))
        edits = log["edits"] if isinstance(log, dict) else log
        targets = sorted(set(log.get("target_metrics", [])) | {m for e in edits for m in e.get("target_metrics", [])})
        dr, nd = item_rate(prd + "_defect")
        dropped = {m for m in dr if m in van and van[m] - dr[m] >= 0.20}
        t_hit = [m for m in targets if m in dropped]; off = sorted(dropped - set(targets))
        tot_t += len(targets); hit_t += len(t_hit); tot_drop += len(dropped); drop_on_target += len(dropped & set(targets))
        lines.append(f"#{task} {prd}: runs {nd}/{nv}, targets {len(targets)}, target dropped {len(t_hit)} {t_hit}, off-target dropped {off}")
lines.append(f"TOTAL targets dropped {hit_t}/{tot_t}; dropped items on target {drop_on_target}/{tot_drop}")
open(os.path.join(OUT, "target_hits.txt"), "w").write("\n".join(lines) + "\n")
print("\n".join(lines))
