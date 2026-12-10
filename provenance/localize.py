"""Requirement-level fault localization on existing generation runs.

For every condition (project, defect PRD, model, pipeline) the runs of that
condition give a spectrum of (run, test metric) pass/fail outcomes. Each PRD
item is scored, ranked, and the ranking is compared with the defect log.

Methods
  ochiai        provenance-graph coverage + Ochiai (proposed)
  graph_only    provenance-graph coverage of failing pairs only (ablation, no passing contrast)
  lexical       idf overlap between the item and the failing metrics' test-plan text
                (traceability by text retrieval, no code)
  section_tag   items in the PRD section named by the failing metric id
                (only where metric ids follow PRD sections, i.e. #37)
  random        analytic expectation for a random ranking

The defect log is read only by ``evaluate`` and never by the scorers.

Usage:  python -m provenance.localize [--out analysis/provenance] [--limit-runs N]
"""
import argparse
import csv
import json
import math
import os
import re
import sys
import time
from collections import defaultdict

from .code_index import index_tests
from .graph import DEFAULTS, RunGraph
from .prd import gold_items, idf, parse_items
from .text import terms

DEFECTS = ("complete", "consistent", "unambiguous")
KS = (1, 3, 5, 10)
# projects whose metric ids are PRD section numbers (checked by hand: 37 uses 2.x.y; 44 and 29 do not)
SECTION_ALIGNED = {"37"}
RUN_RE = re.compile(r"^(\d+)-(\w+?)-(direct|modeling)-iter-(\d+)$")


def find_runs(output_root):
    runs = defaultdict(list)
    for model in sorted(os.listdir(output_root)):
        mdir = os.path.join(output_root, model)
        if not os.path.isdir(mdir):
            continue
        for batch in sorted(os.listdir(mdir)):
            bdir = os.path.join(mdir, batch)
            if not os.path.isdir(bdir):
                continue
            for r in sorted(os.listdir(bdir)):
                m = RUN_RE.match(r)
                if m and os.path.exists(os.path.join(bdir, r, "result.json")):
                    task, prd, pipe, it = m.groups()
                    runs[(task, prd, model, pipe)].append(os.path.join(bdir, r))
    return runs


def metric_texts(task):
    plan = json.load(open(f"benchmark/{task}/evaluation/detailed_test_plan.json", encoding="utf-8"))
    out = {}
    for row in plan:
        mid = row["metric"].split()[0]
        out[mid] = terms(row["metric"] + " " + row.get("description", ""))
    return out


def outcomes(run_dir):
    """[(metric_id, passed, [pytest nodes])] for scored metrics of one run."""
    res = json.load(open(os.path.join(run_dir, "result.json"), encoding="utf-8"))
    out = []
    for mid, v in res["items"].items():
        if v.get("status") not in ("pass", "fail"):
            continue
        out.append((mid, v["status"] == "pass", [c["node"] for c in v.get("cases", [])]))
    return out


def _overlap(item, vocab, I, cw):
    own = set(item.terms)
    ctx = set(item.ctx_terms) - own
    den = sum(I.get(w, 0) for w in own) + cw * sum(I.get(w, 0) for w in ctx)
    if den <= 0:
        return 0.0
    num = sum(I.get(w, 0) for w in own if w in vocab) + cw * sum(I.get(w, 0) for w in ctx if w in vocab)
    return num / den


def score_condition(task, runs, items, I, tests, mtexts, params):
    """Return per-method {item_idx: score} and spectrum statistics."""
    F = P = 0
    ef = defaultdict(float)
    ep = defaultdict(float)
    lex = defaultdict(float)
    sec = defaultdict(float)
    sections = {it.section for it in items}
    fail_metrics = defaultdict(int)
    for rd in runs:
        g = RunGraph(rd, items, I, tests, params)
        if params.get("reach") == "coverage":
            from .coverage_run import cov_path
            cf = cov_path(params["coverage_dir"], rd)
            if os.path.exists(cf):
                g.use_coverage(cf)
                if params.get("granularity") == "line":
                    g.use_lines(cf)
            elif os.path.isdir(os.path.join(rd, "src")):
                raise FileNotFoundError(f"coverage missing for {rd}; run python -m provenance.coverage_run")
            # a run without src/ (generation failed) reaches nothing either way
        for mid, passed, nodes in outcomes(rd):
            r = g.reach(nodes)
            if passed:
                P += 1
                for k, v in r.items():
                    ep[k] += v
            else:
                F += 1
                fail_metrics[mid] += 1
                for k, v in r.items():
                    ef[k] += v
                voc = set(mtexts.get(mid, []))
                for it in items:
                    lex[it.idx] += _overlap(it, voc, I, params["ctx_weight"])
                parts = mid.split(".")
                for depth in (3, 2):
                    s = ".".join(parts[:depth])
                    if s in sections:
                        for it in items:
                            if it.section == s:
                                sec[it.idx] += 1
                        break
    scores = {"ochiai": {}, "graph_only": {}, "lexical": dict(lex), "section_tag": dict(sec)}
    for it in items:
        e_f, e_p = ef.get(it.idx, 0.0), ep.get(it.idx, 0.0)
        den = math.sqrt(F * (e_f + e_p)) if F and (e_f + e_p) > 0 else 0
        scores["ochiai"][it.idx] = e_f / den if den else 0.0
        scores["graph_only"][it.idx] = e_f / F if F else 0.0
    return scores, {"runs": len(runs), "fail_pairs": F, "pass_pairs": P, "fail_metrics": dict(fail_metrics),
                    "ef": dict(ef), "ep": dict(ep)}


def _avg_ranks(score, items):
    vals = sorted(((score.get(it.idx, 0.0), it.idx) for it in items), key=lambda x: -x[0])
    ranks, i = {}, 0
    while i < len(vals):
        j = i
        while j + 1 < len(vals) and abs(vals[j + 1][0] - vals[i][0]) < 1e-12:
            j += 1
        for k in range(i, j + 1):
            ranks[vals[k][1]] = (i + j) / 2 + 1
        i = j + 1
    return ranks


def fuse(scores, items, names, how="rrf", k0=60):
    """Combine rankings. rrf: reciprocal rank fusion (Cormack et al., SIGIR 2009, k0=60);
    lin: mean of min-max normalised scores."""
    out = {}
    if how == "rrf":
        rks = [_avg_ranks(scores[n], items) for n in names]
        for it in items:
            out[it.idx] = sum(1.0 / (k0 + r[it.idx]) for r in rks)
    else:
        norm = []
        for n in names:
            v = [scores[n].get(it.idx, 0.0) for it in items]
            lo, hi = min(v), max(v)
            norm.append({it.idx: ((scores[n].get(it.idx, 0.0) - lo) / (hi - lo) if hi > lo else 0.0) for it in items})
        for it in items:
            out[it.idx] = sum(nm[it.idx] for nm in norm) / len(norm)
    return out


def rank_pessimistic(score, items, gold):
    """Order items by score; within ties, non-gold items come first (no credit for luck)."""
    return sorted((it.idx for it in items), key=lambda i: (-round(score.get(i, 0.0), 9), i in gold, i))


def evaluate(order, gold, n_items, score):
    res = {}
    if not gold or not any(score.get(i, 0) > 0 for i in order):
        return None
    pos = {idx: r + 1 for r, idx in enumerate(order)}
    first = min(pos[g] for g in gold)
    for k in KS:
        top = set(order[:k])
        res[f"hit@{k}"] = 1.0 if top & gold else 0.0
        res[f"p@{k}"] = len(top & gold) / k
        res[f"r@{k}"] = len(top & gold) / len(gold)
    res["first_rank"] = first
    res["mrr"] = 1.0 / first
    res["exam"] = first / n_items
    return res


def random_expectation(n, g):
    res = {}
    for k in KS:
        k2 = min(k, n)
        res[f"hit@{k}"] = 1 - (math.comb(n - g, k2) / math.comb(n, k2) if n - g >= k2 else 0.0)
        res[f"p@{k}"] = g / n
        res[f"r@{k}"] = k2 / n
    res["first_rank"] = (n + 1) / (g + 1)
    res["mrr"] = float("nan")
    res["exam"] = res["first_rank"] / n
    return res


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--output-root", default="output")
    ap.add_argument("--out", default="analysis/provenance")
    ap.add_argument("--limit-runs", type=int, default=0, help="use at most N runs per condition (0 = all)")
    for k, v in DEFAULTS.items():
        ap.add_argument(f"--{k.replace('_', '-')}", type=type(v), default=v)
    ap.add_argument("--reach", choices=["static", "coverage"], default="static",
                    help="static: call-graph guess; coverage: functions executed by each test")
    ap.add_argument("--coverage-dir", default="analysis/provenance/coverage")
    ap.add_argument("--granularity", choices=["function", "line"], default="function",
                    help="with --reach coverage: link PRD items to executed functions or executed statements")
    a = ap.parse_args(argv)
    params = {k: getattr(a, k) for k in DEFAULTS}
    params["reach"], params["coverage_dir"], params["granularity"] = a.reach, a.coverage_dir, a.granularity
    os.makedirs(a.out, exist_ok=True)
    t0 = time.time()

    runs = find_runs(a.output_root)
    rows, rank_rows, spec_rows = [], [], []
    cache = {}
    for (task, prd, model, pipe), rlist in sorted(runs.items()):
        dtype = prd.replace("_defect", "")
        if dtype not in DEFECTS:
            continue
        if a.limit_runs:
            rlist = rlist[: a.limit_runs]
        if task not in cache:
            cache[task] = (index_tests(f"benchmark/{task}/evaluation/tests"), metric_texts(task))
        tests, mtexts = cache[task]
        items = parse_items(f"benchmark/{task}/{prd}_PRD.md")
        I = idf(items)
        golds = gold_items(items, f"benchmark/{task}/{prd}_log.json")
        scores, spec = score_condition(task, rlist, items, I, tests, mtexts, params)
        scores["hybrid_rrf"] = fuse(scores, items, ["ochiai", "lexical"], "rrf")
        scores["hybrid_lin"] = fuse(scores, items, ["ochiai", "lexical"], "lin")

        failing = set(spec["fail_metrics"])
        gold_all = {g["item_idx"] for g in golds if g["item_idx"]}
        gold_det = {g["item_idx"] for g in golds if g["item_idx"] and set(g["targets"]) & failing}
        gold_sec = {g["section"] for g in golds if set(g["targets"]) & failing}
        n_del = sum(1 for g in golds if g["deleted"])
        spec_rows.append({"task": task, "defect": dtype, "model": model, "pipeline": pipe, "runs": spec["runs"],
                          "items": len(items), "fail_pairs": spec["fail_pairs"], "pass_pairs": spec["pass_pairs"],
                          "edits": len(golds), "deleted_edits": n_del, "gold_items": len(gold_all),
                          "detectable_gold": len(gold_det),
                          "failing_metrics": ";".join(f"{k}:{v}" for k, v in sorted(spec["fail_metrics"].items()))})

        for method, sc in scores.items():
            if method == "section_tag" and (task not in SECTION_ALIGNED or not any(sc.values())):
                continue
            for gset_name, gset in (("detectable", gold_det), ("all", gold_all)):
                order = rank_pessimistic(sc, items, gset)
                ev = evaluate(order, gset, len(items), sc)
                if ev is None:
                    continue
                top = order[:10]
                sec_hit = {f"sec_hit@{k}": 1.0 if {i.section for i in items if i.idx in set(order[:k])} & gold_sec else 0.0
                           for k in (1, 3, 5)}
                rows.append({"task": task, "defect": dtype, "model": model, "pipeline": pipe, "method": method,
                             "gold": gset_name, "n_items": len(items), "n_gold": len(gset), **ev, **sec_hit})
                if gset_name == "detectable":
                    rank_rows.append({"task": task, "defect": dtype, "model": model, "pipeline": pipe, "method": method,
                                      "top10": " ".join(f"{i}{'*' if i in gset else ''}:{sc.get(i, 0):.3f}" for i in top)})
            if method == "ochiai":
                for gset_name, gset in (("detectable", gold_det), ("all", gold_all)):
                    if gset:
                        rows.append({"task": task, "defect": dtype, "model": model, "pipeline": pipe, "method": "random",
                                     "gold": gset_name, "n_items": len(items), "n_gold": len(gset),
                                     **random_expectation(len(items), len(gset))})
        print(f"{task} {dtype:11s} {model:20s} {pipe:8s} runs={spec['runs']:2d} F={spec['fail_pairs']:3d} "
              f"gold={len(gold_all)} det={len(gold_det)}", file=sys.stderr)

    def dump(name, data):
        if not data:
            return
        keys = []
        for d in data:
            for k in d:
                if k not in keys:
                    keys.append(k)
        with open(os.path.join(a.out, name), "w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=keys)
            w.writeheader()
            w.writerows(data)

    dump("metrics.csv", rows)
    dump("rankings.csv", rank_rows)
    dump("spectra.csv", spec_rows)
    meta = {"params": params, "runs_root": a.output_root, "limit_runs": a.limit_runs,
            "seconds": round(time.time() - t0, 1), "conditions": len(spec_rows)}
    json.dump(meta, open(os.path.join(a.out, "meta.json"), "w"), indent=2)
    print(json.dumps(meta), file=sys.stderr)


if __name__ == "__main__":
    main()
