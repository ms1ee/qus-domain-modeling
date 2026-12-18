"""RQ3 on 15 tasks: L3 (kg15-1218, kgonly-v1.1) vs L2 (haiku-1210), defective PRDs, Haiku 5.5.
Same aggregation as rq1_1210.py: per task pooled pass rate (sum passed / sum total over 5 runs), mean over tasks;
two-stage bootstrap (tasks, then runs within task), task-paired contrasts, 10,000 draws, seed 20261216.
Also per round trajectory and per condition Mann-Whitney / Cliff's delta.
Usage: python rq3_kg15.py <dir with *-fb2-* and *-fb3-* run folders> <haiku-1210 dir for L0> <outdir>"""
import csv, glob, json, os, sys
import numpy as np
from scipy.stats import mannwhitneyu
D, L0D, OUT = sys.argv[1:4]
B = 10000; rng = np.random.default_rng(20261216)
TASKS = os.environ.get('TASKS', '4 6 7 11 12 18 21 23 25 29 37 43 44 47 48').split()
DEF = ['complete_defect', 'consistent_defect', 'unambiguous_defect']; PIPES = ['direct', 'modeling']
def load(d, lvl):
    out = {}
    for f in glob.glob(f"{d}/*-{lvl}-iter-*/result.json"):
        run = os.path.dirname(f); t, prd, pipe = os.path.basename(run).split('-')[:3]
        r = json.load(open(f)); rounds = []
        for rr in sorted(glob.glob(f"{run}/rounds/*/result.json")):
            x = json.load(open(rr)); rounds.append((x['passed'], x['total']))
        u = json.load(open(f"{run}/usage.json")) if os.path.exists(f"{run}/usage.json") else None
        out.setdefault((t, prd, pipe), []).append(dict(p=r['passed'], n=r['total'], rounds=rounds, usage=u, dir=run))
    return out
L2, L3 = load(D, 'fb2'), load(D, 'fb3')
L0 = {}
for f in glob.glob(f"{L0D}/*-iter-*/result.json"):
    name = os.path.basename(os.path.dirname(f)); parts = name.split('-')
    if parts[3].startswith('fb'): continue
    r = json.load(open(f)); L0.setdefault(tuple(parts[:3]), []).append(dict(p=r['passed'], n=r['total']))
for k in [(t, p, q) for t in TASKS for p in DEF for q in PIPES]:
    assert len(L2.get(k, [])) == 5 and len(L3.get(k, [])) == 5, (k, len(L2.get(k, [])), len(L3.get(k, [])))
print('L2 runs', sum(map(len, L2.values())), 'L3 runs', sum(map(len, L3.values())))

def arr(S, prds, pipes, which='final', rnd=None):
    out = []
    for t in TASKS:
        rows = []
        for p in prds:
            for q in pipes:
                for r in S[(t, p, q)]:
                    if which == 'final': rows.append((r['p'], r['n']))
                    else:  # value after round rnd (carry last if stopped early)
                        rr = r['rounds'][min(rnd, len(r['rounds']) - 1)] if r['rounds'] else (r['p'], r['n'])
                        rows.append(rr)
        out.append(rows)
    return np.array(out, float)
def point(a): return float(np.mean(a[:, :, 0].sum(1) / np.maximum(a[:, :, 1].sum(1), 1)))
T = len(TASKS)
def draws(a, ti):
    ri = rng.integers(0, a.shape[1], (B, T, a.shape[1])); s = a[ti[:, :, None], ri]
    return (s[..., 0].sum(2) / np.maximum(s[..., 1].sum(2), 1)).mean(1)
def ci(x): return round(float(np.percentile(x, 2.5))*100, 1), round(float(np.percentile(x, 97.5))*100, 1)

rows = []
groups = [(p, [p]) for p in DEF] + [('defect_all', DEF)]
for pname, pl in [('direct', ['direct']), ('modeling', ['modeling']), ('both', PIPES)]:
    for g, prds in groups:
        a3, a2 = arr(L3, prds, pl), arr(L2, prds, pl)
        a0 = arr({k: v for k, v in L0.items()}, prds, pl) if all((t, p, q) in L0 for t in TASKS for p in prds for q in pl) else None
        ti = rng.integers(0, T, (B, T)); d3, d2 = draws(a3, ti), draws(a2, ti)
        f3, f2 = arr(L3, prds, pl, 'round', 0), arr(L2, prds, pl, 'round', 0)
        rows.append(dict(pipeline=pname, prd=g, n=int(a3.shape[0]*a3.shape[1]),
                         L0=round(point(a0)*100, 1) if a0 is not None else '',
                         L2_first=round(point(f2)*100, 1), L2=round(point(a2)*100, 1),
                         L3_first=round(point(f3)*100, 1), L3=round(point(a3)*100, 1),
                         diff=round((point(a3)-point(a2))*100, 1), ci=ci(d3 - d2), p_le0=round(float((d3-d2 <= 0).mean()), 4)))
with open(f"{OUT}/rq3_kg15_pooled.csv", 'w', newline='') as f:
    w = csv.DictWriter(f, fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)
for r in rows: print(r)

# trajectory: pass rate after each round (both pipelines, all defects)
traj = []
for rnd in range(6):
    a2r, a3r = arr(L2, DEF, PIPES, 'round', rnd), arr(L3, DEF, PIPES, 'round', rnd)
    ti = rng.integers(0, T, (B, T)); b2, b3 = draws(a2r, ti), draws(a3r, ti)
    traj.append(dict(round=rnd, L2=round(point(a2r)*100, 1), L2_lo=ci(b2)[0], L2_hi=ci(b2)[1],
                     L3=round(point(a3r)*100, 1), L3_lo=ci(b3)[0], L3_hi=ci(b3)[1]))
with open(f"{OUT}/rq3_kg15_rounds.csv", 'w', newline='') as f:
    w = csv.DictWriter(f, fieldnames=list(traj[0])); w.writeheader(); w.writerows(traj)
print(traj)

# per condition
cond = []
def rate(v): return sum(x['p'] for x in v) / sum(x['n'] for x in v)
for t in TASKS:
    for p in DEF:
        for q in PIPES:
            a = [x['p']/x['n'] for x in L3[(t, p, q)]]; b = [x['p']/x['n'] for x in L2[(t, p, q)]]
            mw = mannwhitneyu(a, b, alternative='two-sided').pvalue if len(set(a+b)) > 1 else 1.0
            cd = (sum(x > y for x in a for y in b) - sum(x < y for x in a for y in b)) / 25
            cond.append(dict(task=t, prd=p, pipeline=q, L0=round(rate(L0[(t, p, q)])*100, 1), L2=round(rate(L2[(t, p, q)])*100, 1),
                             L3=round(rate(L3[(t, p, q)])*100, 1), diff=round((rate(L3[(t, p, q)]) - rate(L2[(t, p, q)]))*100, 1),
                             mw_p=round(mw, 4), cliffs=round(cd, 2)))
with open(f"{OUT}/rq3_kg15_conditions.csv", 'w', newline='') as f:
    w = csv.DictWriter(f, fieldnames=list(cond[0])); w.writeheader(); w.writerows(cond)
d = np.array([c['diff'] for c in cond])
print(f"conditions 90: L3>L2 {int((d>0).sum())}, equal {int((d==0).sum())}, L3<L2 {int((d<0).sum())}; MW p<.05: "
      f"{sum(1 for c in cond if c['mw_p']<.05 and c['diff']>0)} up, {sum(1 for c in cond if c['mw_p']<.05 and c['diff']<0)} down")
# per task
pt = []
for t in TASKS:
    l2 = sum(rate(L2[(t, p, q)]) for p in DEF for q in PIPES) / 6; l3 = sum(rate(L3[(t, p, q)]) for p in DEF for q in PIPES) / 6
    pt.append(dict(task=t, L2=round(l2*100, 1), L3=round(l3*100, 1), diff=round((l3-l2)*100, 1)))
print(pt)
with open(f"{OUT}/rq3_kg15_tasks.csv", 'w', newline='') as f:
    w = csv.DictWriter(f, fieldnames=list(pt[0])); w.writeheader(); w.writerows(pt)
# truncations / stop reasons
for lvl, S in [('L2', L2), ('L3', L3)]:
    trunc = sum(1 for v in S.values() for r in v if r['usage'] and (r['usage']['codegen'].get('stop_reason') == 'max_tokens'
                or any(x.get('stop_reason') == 'max_tokens' for x in r['usage'].get('repairs', []))))
    allpass0 = sum(1 for v in S.values() for r in v if r['rounds'] and r['rounds'][0][0] == r['rounds'][0][1])
    print(lvl, 'runs with a max_tokens stop', trunc, '| runs passing all at round 0', allpass0)
