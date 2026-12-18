"""Pilot: L2 (haiku-1210), L3 (kg15), oracle location (fb2o), clarification (fb2c) on tasks 21 29 12 23, direct.
Same aggregation as rq3_kg15.py. Also: per-round targeted-item repair, questions and matches, vanilla false alarms.
Usage: PYTHONPATH=<repo> python pilot.py <pilot dir> <cmp15 dir (fb2, fb3)> <benchmark> <outdir>"""
import collections, csv, glob, json, os, sys
import numpy as np
from provenance.prd import parse_items, gold_items
P, C, BENCH, OUT = sys.argv[1:5]
TASKS = ['21', '29', '12', '23']; DEF = ['complete_defect', 'consistent_defect', 'unambiguous_defect']
B = 10000; rng = np.random.default_rng(20261216)
def runs(pat):
    out = {}
    for f in glob.glob(pat):
        d = os.path.dirname(f); t, p, pipe = os.path.basename(d).split('-')[:3]
        if pipe != 'direct' or t not in TASKS: continue
        out.setdefault((t, p), []).append(d)
    return out
S = {'L2': runs(f"{C}/*-direct-fb2-iter-*/result.json"), 'L3': runs(f"{C}/*-direct-fb3-iter-*/result.json"),
     'Oracle': runs(f"{P}/*-direct-fb2o-iter-*/result.json"), 'Clarify': runs(f"{P}/*-direct-fb2c-iter-*/result.json")}
for k, v in S.items():
    print(k, {p: sum(len(v.get((t, p), [])) for t in TASKS) for p in DEF + ['vanilla']})
def res(d): return json.load(open(f"{d}/result.json"))
def r0(d): return json.load(open(f"{d}/rounds/00/result.json"))
def arr(lvl, prds, first=False):
    return np.array([[((r0(d) if first else res(d))['passed'], (r0(d) if first else res(d))['total'])
                      for p in prds for d in sorted(S[lvl][(t, p)])] for t in TASKS], float)
def point(a): return float(np.mean(a[:, :, 0].sum(1) / a[:, :, 1].sum(1)))
T = len(TASKS)
def draws(a, ti):
    ri = rng.integers(0, a.shape[1], (B, T, a.shape[1])); s = a[ti[:, :, None], ri]
    return (s[..., 0].sum(2) / s[..., 1].sum(2)).mean(1)
def ci(x): return round(float(np.percentile(x, 2.5))*100, 1), round(float(np.percentile(x, 97.5))*100, 1)
rows = []
for g, prds in [(p, [p]) for p in DEF] + [('all', DEF)]:
    base = arr('L2', prds); ti = rng.integers(0, T, (B, T)); db = draws(base, ti)
    for lvl in ['L2', 'L3', 'Oracle', 'Clarify']:
        a = arr(lvl, prds); da = draws(a, ti)
        rows.append(dict(prd=g, level=lvl, n=a.shape[0]*a.shape[1], first=round(point(arr(lvl, prds, True))*100, 1),
                         final=round(point(a)*100, 1), diff_vs_L2=round((point(a)-point(base))*100, 1),
                         ci=ci(da - db) if lvl != 'L2' else ''))
for r in rows: print(r)
with open(f"{OUT}/pilot_pooled.csv", 'w', newline='') as f:
    w = csv.DictWriter(f, fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)
# recovery vs vanilla L0/L2 per task (pooled): vanilla L0 from haiku-1210
# targeted failures: repaired next round
gold = {}
for t in TASKS:
    for p in DEF:
        g = gold_items(parse_items(f"{BENCH}/{t}/{p}_PRD.md"), f"{BENCH}/{t}/{p}_log.json")
        gold[(t, p)] = {m for e in g for m in e['targets']}
print("== targeted failed items repaired in the next round ==")
for lvl in S:
    n = fx = 0; fin = tot_fail = 0
    for (t, p), ds in S[lvl].items():
        if p not in DEF: continue
        for d in ds:
            R = [json.load(open(f)) for f in sorted(glob.glob(f"{d}/rounds/*/result.json"))]
            for i in range(len(R) - 1):
                for m, it in R[i]['items'].items():
                    if it['status'] != 'pass' and m in gold[(t, p)]:
                        n += 1; fx += R[i + 1]['items'].get(m, {}).get('status') == 'pass'
            for m, it in res(d)['items'].items():
                if it['status'] != 'pass':
                    tot_fail += 1; fin += m in gold[(t, p)]
    print(f"{lvl:8s} targeted failed items {n:4d}, fixed next round {fx/n:.2f} | final failures {tot_fail}, targeted {fin/max(tot_fail,1):.2f}")
# questions
print("== questions (clarify) ==")
for p in DEF + ['vanilla']:
    rounds = asked = matched = runs_asked = 0
    for t in TASKS:
        for d in S['Clarify'].get((t, p), []):
            u = json.load(open(f"{d}/usage.json")); any_q = False
            for x in u.get('repairs', []):
                c = x.get('clarify') or {}; rounds += 1
                if c.get('asked'): asked += 1; any_q = True
                matched += any(c.get('matched') or [])
            runs_asked += any_q
    print(f"{p:20s} repair rounds {rounds:4d}, with a question {asked:4d}, matched {matched:4d}, runs with a question {runs_asked}")
