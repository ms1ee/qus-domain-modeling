"""Why L3 did not beat L2: (a) did the evidence contain the defective requirement, and did that help;
(b) what the remaining failures are. Defect logs are used only here, for analysis.
Usage: PYTHONPATH=<repo> python why_l3.py <cmp dir with fb2+fb3 runs> <benchmark dir> <outdir> (TASKS env)"""
import collections, csv, glob, json, os, sys
from provenance.prd import parse_items, gold_items
D, BENCH, OUT = sys.argv[1:4]
TASKS = os.environ.get('TASKS', '4 6 7 11 12 18 21 23 25 29 37 43 44 47 48').split()
DEF = ['complete_defect', 'consistent_defect', 'unambiguous_defect']
gold = {}
for t in TASKS:
    for p in DEF:
        items = parse_items(f"{BENCH}/{t}/{p}_PRD.md")
        g = gold_items(items, f"{BENCH}/{t}/{p}_log.json")
        tgt = collections.defaultdict(set); deleted = set(); allt = set()
        for e in g:
            for m in e['targets']:
                allt.add(m)
                if e['deleted']: deleted.add(m)
                elif e['item_idx']: tgt[m].add(e['item_idx'])
        gold[(t, p)] = (tgt, deleted, allt)
def status(res, m): return res['items'].get(m, {}).get('status')
def rounds(run):
    return [json.load(open(f)) for f in sorted(glob.glob(f"{run}/rounds/*/result.json"))]

# (a) evidence hit and next-round repair of targeted failures
ev = collections.Counter(); ev_rows = []
for run in sorted(glob.glob(f"{D}/*-fb3-iter-*")):
    t, p, pipe = os.path.basename(run).split('-')[:3]
    if t not in TASKS or p not in DEF: continue
    tgt, deleted, allt = gold[(t, p)]; R = rounds(run)
    for r in range(len(R) - 1):
        f = f"{run}/rounds/{r:02d}/kg/evidence.json"
        if not os.path.exists(f): continue
        for e in json.load(open(f))['failing']:
            m = e['metric']
            if m not in allt: kind = 'untargeted'
            elif m in tgt: kind = 'targeted_modified'
            else: kind = 'targeted_deleted'
            linked = [x['item'] for x in e['linked_items']]
            hit = bool(tgt.get(m) and set(linked) & tgt[m])
            rank = min((linked.index(i) + 1 for i in tgt.get(m, ()) if i in linked), default=None)
            fixed = status(R[r + 1], m) == 'pass'
            ev_rows.append(dict(task=t, prd=p, pipeline=pipe, run=os.path.basename(run), round=r, metric=m, kind=kind,
                                n_linked=len(linked), gold_in_evidence=int(hit), gold_rank=rank or '', fixed_next=int(fixed)))
# same next-round repair rate at L2 (no evidence), for the same kinds
l2_rows = []
for run in sorted(glob.glob(f"{D}/*-fb2-iter-*")):
    t, p, pipe = os.path.basename(run).split('-')[:3]
    if t not in TASKS or p not in DEF: continue
    tgt, deleted, allt = gold[(t, p)]; R = rounds(run)
    for r in range(len(R) - 1):
        for m, it in R[r]['items'].items():
            if it.get('status') == 'pass': continue
            kind = 'untargeted' if m not in allt else ('targeted_modified' if m in tgt else 'targeted_deleted')
            l2_rows.append(dict(kind=kind, fixed_next=int(status(R[r + 1], m) == 'pass')))
with open(f"{OUT}/why_evidence.csv", 'w', newline='') as fh:
    w = csv.DictWriter(fh, fieldnames=list(ev_rows[0])); w.writeheader(); w.writerows(ev_rows)
def rate(rows, **kw):
    s = [r for r in rows if all(r[k] == v for k, v in kw.items())]
    return len(s), (sum(r['fixed_next'] for r in s) / len(s) if s else float('nan'))
print("== (a) failed items in L3 evidence (item x round) ==")
for kind in ['targeted_modified', 'targeted_deleted', 'untargeted']:
    n3, f3 = rate(ev_rows, kind=kind); n2, f2 = rate(l2_rows, kind=kind)
    print(f"{kind:18s} L3 n={n3:5d} fixed next round {f3:.2f} | L2 n={n2:5d} fixed next round {f2:.2f}")
tm = [r for r in ev_rows if r['kind'] == 'targeted_modified']
hit = [r for r in tm if r['gold_in_evidence']]; miss = [r for r in tm if not r['gold_in_evidence']]
print(f"targeted_modified: gold requirement in evidence {len(hit)}/{len(tm)} = {len(hit)/len(tm):.2f}; "
      f"rank 1 {sum(1 for r in hit if r['gold_rank']==1)/len(tm):.2f}")
print(f"  fixed next round: gold in evidence {sum(r['fixed_next'] for r in hit)/max(len(hit),1):.2f} (n={len(hit)}), "
      f"not in evidence {sum(r['fixed_next'] for r in miss)/max(len(miss),1):.2f} (n={len(miss)})")
# per defect type
for p in DEF:
    s = [r for r in tm if r['prd'] == p]; h = [r for r in s if r['gold_in_evidence']]
    if s: print(f"  {p:20s} n={len(s):4d} in evidence {len(h)/len(s):.2f} fixed(hit) {sum(r['fixed_next'] for r in h)/max(len(h),1):.2f} "
                f"fixed(miss) {sum(r['fixed_next'] for r in s if not r['gold_in_evidence'])/max(len(s)-len(h),1):.2f}")
# (b) composition of final failures
print("== (b) failures after the last round ==")
comp = []
for lvl in ['fb2', 'fb3']:
    c = collections.Counter(); tot = collections.Counter()
    for run in sorted(glob.glob(f"{D}/*-{lvl}-iter-*")):
        t, p, pipe = os.path.basename(run).split('-')[:3]
        if t not in TASKS or p not in DEF: continue
        tgt, deleted, allt = gold[(t, p)]; res = json.load(open(f"{run}/result.json"))
        for m, it in res['items'].items():
            tot[p] += 1
            if it.get('status') == 'pass': continue
            kind = 'untargeted' if m not in allt else ('targeted_modified' if m in tgt else 'targeted_deleted')
            c[(p, kind)] += 1
    for p in DEF + ['all']:
        ks = ['targeted_modified', 'targeted_deleted', 'untargeted']
        v = {k: (sum(c[(q, k)] for q in DEF) if p == 'all' else c[(p, k)]) for k in ks}
        n = sum(v.values()); items = sum(tot.values()) if p == 'all' else tot[p]
        row = dict(level=lvl.replace('fb', 'L'), prd=p, items=items, failed=n, **v,
                   targeted_share=round((v['targeted_modified'] + v['targeted_deleted']) / max(n, 1), 2))
        comp.append(row); print(row)
with open(f"{OUT}/why_final_failures.csv", 'w', newline='') as fh:
    w = csv.DictWriter(fh, fieldnames=list(comp[0])); w.writeheader(); w.writerows(comp)
# share of all test items that are targeted at all (base rate)
