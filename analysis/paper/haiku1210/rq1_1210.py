"""RQ1 / feedback statistics for haiku-1210 (15 tasks x 4 PRDs x 2 pipelines x L0/L1/L2 x 5).
Value of a cell = mean over tasks of the task's pooled pass rate (sum passed / sum total over its 5 runs),
as in results-1210.md. CIs: two-stage bootstrap (tasks, then runs within each task), 10,000 draws, seed 20261216.
Run: python rq1_1210.py <haiku-1210 dir> <outdir>"""
import csv, glob, json, os, random, sys
import numpy as np
B = 10000; rng = np.random.default_rng(20261216)
D, OUT = sys.argv[1], sys.argv[2]
TASKS = ['4','6','7','11','12','18','21','23','25','29','37','43','44','47','48']
PRDS = ['vanilla', 'complete_defect', 'consistent_defect', 'unambiguous_defect']
runs = {}  # (task, prd, pipe, lvl) -> list of (passed, total, first_passed, first_total)
for f in glob.glob(f"{D}/*-iter-*/result.json"):
    name = os.path.basename(os.path.dirname(f)); d = json.load(open(f))
    parts = name.split('-'); task, prd, pipe = parts[0], parts[1], parts[2]
    lvl = parts[3] if parts[3].startswith('fb') else 'fb0'
    r0 = os.path.join(os.path.dirname(f), 'rounds', '00', 'result.json')
    first = json.load(open(r0)) if os.path.exists(r0) else d
    runs.setdefault((task, prd, pipe, lvl), []).append((d['passed'], d['total'], first['passed'], first['total']))
assert all(len(v) == 5 for v in runs.values()), {k: len(v) for k, v in runs.items() if len(v) != 5}
print('cells', len(runs), 'runs', sum(len(v) for v in runs.values()))

def arr(prds, pipes, lvl, first=False):
    """array [task, run, (passed,total)] stacked over the given prds/pipes (runs concatenated per task)"""
    out = []
    for t in TASKS:
        rows = [(r[2], r[3]) if first else (r[0], r[1]) for p in prds for pp in pipes for r in runs[(t, p, pp, lvl)]]
        out.append(rows)
    return np.array(out, dtype=float)  # T x R x 2

def point(a):  # mean over tasks of pooled rate (task with total 0 -> 0)
    return float(np.mean(a[:, :, 0].sum(1) / a[:, :, 1].sum(1)))

def draws(a, ti, ri):  # vectorised bootstrap: ti B x T task idx, ri B x T x R run idx
    sel = a[ti[:, :, None], ri]          # B x T x R x 2
    return (sel[..., 0].sum(2) / sel[..., 1].sum(2)).mean(1)

T = len(TASKS)
def idx(R):
    return rng.integers(0, T, (B, T)), rng.integers(0, R, (B, T, R))

def ci(x): return np.percentile(x, 2.5), np.percentile(x, 97.5)
PIPES = {'direct': ['direct'], 'modeling': ['modeling'], 'both': ['direct', 'modeling']}
DEF = PRDS[1:]
groups = {p: [p] for p in PRDS} | {'defect_all': DEF}
rows = []
for pipe, pl in PIPES.items():
    for g, prds in groups.items():
        for lvl in ['fb0', 'fb1', 'fb2']:
            a = arr(prds, pl, lvl); ti, ri = idx(a.shape[1]); b = draws(a, ti, ri); lo, hi = ci(b)
            row = dict(pipeline=pipe, prd=g, level=lvl.replace('fb', 'L'), n_runs=int(a.shape[0]*a.shape[1]),
                       mean=round(point(a)*100, 1), ci_lo=round(lo*100, 1), ci_hi=round(hi*100, 1))
            if lvl != 'fb0':
                f0 = arr(prds, pl, lvl, first=True); row['first'] = round(point(f0)*100, 1)
            rows.append(row)
with open(f"{OUT}/rq1_1210_cells.csv", 'w', newline='') as f:
    w = csv.DictWriter(f, fieldnames=['pipeline','prd','level','n_runs','mean','ci_lo','ci_hi','first']); w.writeheader(); w.writerows(rows)

# contrasts with a shared task draw (paired by task): drop = defect L0 - vanilla L0; gain = Lk - L0 (same prd)
con = []
def contrast(a, b, label):
    ti = rng.integers(0, T, (B, T))
    da = draws(a, ti, rng.integers(0, a.shape[1], (B, T, a.shape[1])))
    db = draws(b, ti, rng.integers(0, b.shape[1], (B, T, b.shape[1])))
    diff = da - db; lo, hi = ci(diff)
    # recovery R = (P_dk - P_d0)/(P_v0 - P_d0) handled separately
    con.append(dict(contrast=label, diff=round((point(a)-point(b))*100, 1), ci_lo=round(lo*100, 1), ci_hi=round(hi*100, 1),
                    p_le0=round(float((diff <= 0).mean()), 4)))
for pipe, pl in PIPES.items():
    v0 = arr(['vanilla'], pl, 'fb0')
    for g, prds in [(p, [p]) for p in DEF] + [('defect_all', DEF)]:
        d0 = arr(prds, pl, 'fb0')
        contrast(d0, v0, f"{pipe} {g}: L0 defect - L0 vanilla")
        for lvl in ['fb1', 'fb2']:
            contrast(arr(prds, pl, lvl), d0, f"{pipe} {g}: {lvl.replace('fb','L')} - L0")
        contrast(arr(prds, pl, 'fb2'), arr(prds, pl, 'fb1'), f"{pipe} {g}: L2 - L1")
        contrast(arr(prds, pl, 'fb2'), arr(['vanilla'], pl, 'fb2'), f"{pipe} {g}: L2 defect - L2 vanilla")
# pipeline effect at L0 on defect PRDs (unpaired by run, paired by task)
contrast(arr(DEF, ['modeling'], 'fb0'), arr(DEF, ['direct'], 'fb0'), "defect_all L0: modeling - direct")
contrast(arr(DEF, ['modeling'], 'fb2'), arr(DEF, ['direct'], 'fb2'), "defect_all L2: modeling - direct")
with open(f"{OUT}/rq1_1210_contrasts.csv", 'w', newline='') as f:
    w = csv.DictWriter(f, fieldnames=list(con[0])); w.writeheader(); w.writerows(con)

# recovery per task x prd x pipeline (drop >= 10 %p), as in the paper
rec = []
def rate(v): return sum(r[0] for r in v) / sum(r[1] for r in v)
for t in TASKS:
    for pipe in ['direct', 'modeling']:
        pv = rate(runs[(t, 'vanilla', pipe, 'fb0')])
        for prd in DEF:
            p0 = rate(runs[(t, prd, pipe, 'fb0')])
            if pv - p0 < 0.10: continue
            r = {lvl: (rate(runs[(t, prd, pipe, lvl)]) - p0) / (pv - p0) for lvl in ['fb1', 'fb2']}
            rec.append(dict(task=t, prd=prd, pipeline=pipe, vanilla=round(pv*100,1), L0=round(p0*100,1),
                            R1=round(r['fb1'], 2), R2=round(r['fb2'], 2)))
with open(f"{OUT}/rq1_1210_recovery.csv", 'w', newline='') as f:
    w = csv.DictWriter(f, fieldnames=list(rec[0])); w.writeheader(); w.writerows(rec)
R1 = np.array([x['R1'] for x in rec]); R2 = np.array([x['R2'] for x in rec])
def bmed(x):
    m = np.median(x[rng.integers(0, len(x), (B, len(x)))], 1); return ci(m)
print(f"recovery combos {len(rec)}; R1<0 {int((R1<0).sum())}; R2>1 {int((R2>1).sum())}; R2>=1 {int((R2>=1).sum())}")
print(f"median R1 {np.median(R1):.2f} {tuple(round(v,2) for v in bmed(R1))}; median R2 {np.median(R2):.2f} {tuple(round(v,2) for v in bmed(R2))}")
print(f"mean R1 {R1.mean():.2f}; mean R2 {R2.mean():.2f}")
for c in con: print(c)
