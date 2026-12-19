"""Full-scale location oracle (oracle15-1219, fb2o) vs L2 (haiku-1210 fb2) vs L3 (kg15 fb3), defective PRDs.
Aggregation as in rq3_kg15.py: per task pooled pass rate, mean over tasks; two-stage bootstrap paired by task.
Usage: PYTHONPATH=<repo with provenance> python oracle15.py <L2 dir> <L3 dir1,dir2> <oracle dir1,dir2> <benchmark> <out>"""
import csv, glob, json, os, sys
import numpy as np
from provenance.prd import parse_items, gold_items
L2D, L3D, OD, BENCH, OUT = sys.argv[1:6]
TASKS = '4 6 7 11 12 18 21 23 25 29 37 43 44 47 48'.split(); DEF = ['complete_defect', 'consistent_defect', 'unambiguous_defect']
B = 10000; rng = np.random.default_rng(20261216)
def load(dirs, tag):
    S = {}
    for d in dirs.split(','):
        for f in glob.glob(f"{d}/*-{tag}-iter-*/result.json"):
            run = os.path.dirname(f); t, p, pipe = os.path.basename(run).split('-')[:3]
            if p not in DEF or not os.path.exists(run + '/usage.json'): continue
            R = [json.load(open(x)) for x in sorted(glob.glob(f"{run}/rounds/*/result.json"))]
            S.setdefault((t, p, pipe), []).append(dict(final=json.load(open(f)), rounds=R))
    return S
S = {'L2': load(L2D, 'fb2'), 'L3': load(L3D, 'fb3'), 'Oracle': load(OD, 'fb2o')}
for k, v in S.items(): print(k, 'runs', sum(map(len, v.values())))
def avail(pipes):
    return [t for t in TASKS if all(len(S[l].get((t, p, q), [])) == 5 for l in S for p in DEF for q in pipes)]
def arr(lvl, tasks, prds, pipes, rnd=None):
    out = []
    for t in tasks:
        rows = []
        for p in prds:
            for q in pipes:
                for r in S[lvl][(t, p, q)]:
                    x = r['final'] if rnd is None else (r['rounds'][min(rnd, len(r['rounds']) - 1)] if r['rounds'] else r['final'])
                    rows.append((x['passed'], x['total']))
        out.append(rows)
    return np.array(out, float)
def point(a): return float(np.mean(a[:, :, 0].sum(1) / a[:, :, 1].sum(1)))
def draws(a, ti):
    T = a.shape[0]; ri = rng.integers(0, a.shape[1], (B, T, a.shape[1])); s = a[ti[:, :, None], ri]
    return (s[..., 0].sum(2) / s[..., 1].sum(2)).mean(1)
def ci(x): return f"[{np.percentile(x, 2.5)*100:.1f}, {np.percentile(x, 97.5)*100:.1f}]"
rows = []
for pname, pipes in [('direct', ['direct']), ('modeling', ['modeling']), ('both', ['direct', 'modeling'])]:
    tasks = avail(pipes)
    if not tasks: continue
    for g, prds in [(p, [p]) for p in DEF] + [('all', DEF)]:
        T = len(tasks); ti = rng.integers(0, T, (B, T))
        a2 = arr('L2', tasks, prds, pipes); d2 = draws(a2, ti)
        row = dict(pipeline=pname, prd=g, tasks=T)
        for l in ['L2', 'L3', 'Oracle']:
            a = arr(l, tasks, prds, pipes); row[l + '_first'] = round(point(arr(l, tasks, prds, pipes, 0))*100, 1); row[l] = round(point(a)*100, 1)
            if l != 'L2':
                da = draws(a, ti); row[l + '_vs_L2'] = round((point(a) - point(a2))*100, 1); row[l + '_ci'] = ci(da - d2)
        rows.append(row); print(row)
with open(f"{OUT}/oracle15_pooled.csv", 'w', newline='') as f:
    w = csv.DictWriter(f, fieldnames=list(rows[-1])); w.writeheader(); w.writerows(rows)
# targeted failed items repaired next round; final failure composition
gold = {}
for t in TASKS:
    for p in DEF:
        g = gold_items(parse_items(f"{BENCH}/{t}/{p}_PRD.md"), f"{BENCH}/{t}/{p}_log.json")
        gold[(t, p)] = {m for e in g for m in e['targets']}
print('== targeted failed items fixed in the next round / final failures on targeted items ==')
for l in S:
    n = fx = ff = ft = 0
    for (t, p, q), runs in S[l].items():
        for r in runs:
            R = r['rounds']
            for i in range(len(R) - 1):
                for m, it in R[i]['items'].items():
                    if it['status'] != 'pass' and m in gold[(t, p)]:
                        n += 1; fx += R[i + 1]['items'].get(m, {}).get('status') == 'pass'
            for m, it in r['final']['items'].items():
                if it['status'] != 'pass': ff += 1; ft += m in gold[(t, p)]
    print(f"{l:7s} targeted failed {n:5d} fixed next {fx/max(n,1):.3f} | final failures {ff}, targeted share {ft/max(ff,1):.3f}")
# rounds trajectory (both pipelines, tasks available)
tasks = avail(['direct', 'modeling']) or avail(['direct'])
pipes = ['direct', 'modeling'] if avail(['direct', 'modeling']) else ['direct']
traj = [dict(round=k, **{l: round(point(arr(l, tasks, DEF, pipes, k))*100, 1) for l in S}) for k in range(6)]
print(traj)
with open(f"{OUT}/oracle15_rounds.csv", 'w', newline='') as f:
    w = csv.DictWriter(f, fieldnames=list(traj[0])); w.writeheader(); w.writerows(traj)
