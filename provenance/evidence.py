"""Provenance-graph evidence blocks: the text an LLM receives as "PG feedback".

For each generation run and each failing test metric, the block lists
  1. the failing test (id and pytest node)                       <- result.json
  2. the code that test actually executed, with constant values  <- coverage file + src/
  3. the PRD items linked to that code, with link strength and
     the shared terms that created the link                      <- provenance graph
  4. linked item pairs that share terms but state different numbers
     (candidate inconsistencies; a heuristic, not a verdict)     <- PRD text
and, once per condition, the Ochiai suspiciousness of PRD items across all
runs of that condition (spectrum).

Two variants are written so the information level can be matched in experiments:
  L2: failing test ids only (what feedback level 2 already gives) + PG evidence
  L3: L2 + the assertion/error message of each failing test case
The defect log is never read here.

Usage:
  python -m provenance.evidence                          # all defect runs (needs coverage files)
  python -m provenance.evidence --task 44 --prd consistent_defect --model Claude-Opus-5.5
Output:
  analysis/provenance/evidence/<model>/<batch>/<run>.json      structured evidence
  analysis/provenance/evidence/<model>/<batch>/<run>.L2.md     text block, level 2
  analysis/provenance/evidence/<model>/<batch>/<run>.L3.md     text block, level 3
"""
import argparse
import ast
import json
import os
import re
import sys

from .code_index import index_tests
from .coverage_run import cov_path
from .graph import DEFAULTS, RunGraph
from .localize import find_runs, metric_texts, score_condition
from .prd import idf, parse_items

TOP_ITEMS = 8        # linked PRD items shown per failing test
TOP_SPECTRUM = 8     # items shown in the condition-level Ochiai summary
MAX_CONST_CHARS = 240
_NUM = re.compile(r"\d+(?:\.\d+)?")


def _const_source(src_dir, file, name):
    path = os.path.join(src_dir, file)
    try:
        source = open(path, encoding="utf-8", errors="replace").read()
        tree = ast.parse(source)
    except (OSError, SyntaxError):
        return None
    for st in tree.body:
        targets = st.targets if isinstance(st, ast.Assign) else [st.target] if isinstance(st, ast.AnnAssign) else []
        if any(isinstance(t, ast.Name) and t.id == name for t in targets):
            seg = " ".join((ast.get_source_segment(source, st) or "").split())
            return seg if len(seg) <= MAX_CONST_CHARS else seg[: MAX_CONST_CHARS - 3] + "..."
    return None


def _signature(src_dir, sid):
    file, qual = sid.split("::", 1)
    try:
        tree = ast.parse(open(os.path.join(src_dir, file), encoding="utf-8", errors="replace").read())
    except (OSError, SyntaxError):
        return qual
    parts = qual.split(".")
    nodes = tree.body
    fn = None
    for p in parts:
        fn = next((n for n in nodes if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))
                   and n.name == p), None)
        if fn is None:
            return qual
        nodes = fn.body
    if isinstance(fn, (ast.FunctionDef, ast.AsyncFunctionDef)):
        args = [a.arg for a in fn.args.args if a.arg not in ("self", "cls")]
        return f"{file[:-3].replace('/', '.')}.{qual}({', '.join(args)})"
    return f"{file[:-3].replace('/', '.')}.{qual}"


def _conflicts(linked, items_by_idx, I):
    """Pairs of linked items sharing an informative term but stating different numbers."""
    out = []
    ids = [l["item"] for l in linked]
    for i in range(len(ids)):
        for j in range(i + 1, len(ids)):
            a, b = items_by_idx[ids[i]], items_by_idx[ids[j]]
            shared = (set(a.terms) | set(a.ctx_terms)) & (set(b.terms) | set(b.ctx_terms))
            informative = [w for w in shared if not w[0].isdigit() and I.get(w, 0) >= 1.0]
            na, nb = set(_NUM.findall(a.text)), set(_NUM.findall(b.text))
            if informative and na and nb and na != nb:
                out.append({"a": a.idx, "b": b.idx, "shared_terms": sorted(informative)[:5],
                            "numbers_a": sorted(na), "numbers_b": sorted(nb)})
    return out[:3]


def build_run_evidence(run_dir, items, I, tests, params, cov_root, cov_file=None, modeling_dir=None,
                       fail_statuses=("fail",)):
    res = json.load(open(os.path.join(run_dir, "result.json"), encoding="utf-8"))
    src = os.path.join(run_dir, "src")
    g = RunGraph(run_dir, items, I, tests, params, modeling_dir=modeling_dir)
    cf = cov_file or cov_path(cov_root, run_dir)
    used_coverage = os.path.exists(cf)
    if used_coverage:
        g.use_coverage(cf)
    by_idx = {it.idx: it for it in items}
    blocks = []
    for mid, v in res["items"].items():
        if v.get("status") not in fail_statuses:
            continue
        nodes = [c["node"] for c in v.get("cases", [])]
        messages = [(c["node"], (c.get("message") or "").strip()) for c in v.get("cases", [])
                    if c.get("status") != "pass" and c.get("message")]
        executed, consts = [], []
        for node in nodes:
            for sid in g.reached(node):
                sym = g.symbols.get(sid)
                if sym is None:
                    continue
                if sym.kind == "const":
                    val = _const_source(src, sym.file, sym.name)
                    if val and val not in consts:
                        consts.append(val)
                elif sym.kind == "function":
                    sig = _signature(src, sid)
                    if sig not in executed:
                        executed.append(sig)
        r = g.reach(nodes)
        linked = []
        for idx, strength in sorted(r.items(), key=lambda x: -x[1])[:TOP_ITEMS]:
            best = g.explain(nodes, idx, top=1)
            via, shared = (best[0][2], best[0][4]) if best else ("", [])
            linked.append({"item": idx, "section": by_idx[idx].section, "text": by_idx[idx].text,
                           "strength": round(strength, 3), "via": via, "shared_terms": shared})
        via_fns = [l["via"] for l in linked if l["via"]]
        via_sigs = [_signature(src, v) for v in via_fns if g.symbols.get(v) and g.symbols[v].kind == "function"]
        via_sigs = list(dict.fromkeys(via_sigs))
        executed = [e for e in via_sigs if e in executed] + [e for e in executed if e not in via_sigs]
        blocks.append({"metric": mid, "nodes": nodes, "executed": executed, "constants": consts,
                       "linked_items": linked, "conflict_pairs": _conflicts(linked, by_idx, I),
                       "messages": messages})
    return {"run": run_dir, "used_coverage": used_coverage, "failing": blocks}


def _first_error(msg, limit=200):
    """The first assertion/error line of a pytest failure message, without the 'E' gutter."""
    for line in msg.splitlines():
        t = line.strip()
        if t.startswith("E "):
            t = t[1:].strip()
            if t:
                return t[:limit]
    return " ".join(msg.split())[:limit]


def render(ev, spectrum, level):
    lines = []
    for b in ev["failing"]:
        lines.append(f"[Failing test] {b['metric']}  " + "; ".join(n.split('/')[-1] for n in b["nodes"]))
        if level == "L3":
            for node, msg in b["messages"]:
                lines.append(f"  message: {_first_error(msg)}")
        if b["executed"] or b["constants"]:
            lines.append("[Executed code during this test]")
            for e in b["executed"][:6]:
                lines.append(f"  {e}")
            for c in b["constants"][:4]:
                lines.append(f"  reads {c}")
        if b["linked_items"]:
            lines.append("[PRD items linked to the executed code]  (strength; shared terms)")
            for l in b["linked_items"]:
                lines.append(f"  §{l['section']} b{l['item']} \"{l['text']}\"")
                lines.append(f"      <- {l['via'].split('::')[-1]}  {l['strength']:.2f}; {', '.join(l['shared_terms'])}")
        for c in b["conflict_pairs"]:
            lines.append(f"[Possible conflict] b{c['a']} {c['numbers_a']} vs b{c['b']} {c['numbers_b']} "
                         f"(shared: {', '.join(c['shared_terms'])})")
        lines.append("")
    if spectrum:
        lines.append(f"[Across {spectrum['runs']} runs of this PRD] suspiciousness of PRD items (Ochiai):")
        lines.append("  " + ", ".join(f"§{s} b{i} {v:.2f}" for i, s, v in spectrum["top"]))
    return "\n".join(lines).rstrip() + "\n"


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--output-root", default="output")
    ap.add_argument("--coverage-dir", default="analysis/provenance/coverage")
    ap.add_argument("--out", default="analysis/provenance/evidence")
    ap.add_argument("--task")
    ap.add_argument("--prd")
    ap.add_argument("--model")
    a = ap.parse_args(argv)
    params = dict(DEFAULTS, reach="coverage", coverage_dir=a.coverage_dir, granularity="function")
    n = 0
    for (task, prd, model, pipe), rlist in sorted(find_runs(a.output_root).items()):
        if prd == "vanilla" or (a.task and task != a.task) or (a.prd and prd != a.prd) or (a.model and model != a.model):
            continue
        items = parse_items(f"benchmark/{task}/{prd}_PRD.md")
        I = idf(items)
        tests = index_tests(f"benchmark/{task}/evaluation/tests")
        scores, spec = score_condition(task, rlist, items, I, tests, metric_texts(task), params)
        top = sorted(scores["ochiai"].items(), key=lambda x: -x[1])[:TOP_SPECTRUM]
        sec = {it.idx: it.section for it in items}
        spectrum = {"runs": spec["runs"], "top": [(i, sec[i], v) for i, v in top if v > 0]}
        for rd in rlist:
            if not os.path.isdir(os.path.join(rd, "src")):
                continue
            ev = build_run_evidence(rd, items, I, tests, params, a.coverage_dir)
            ev["condition"] = {"task": task, "prd": prd, "model": model, "pipeline": pipe}
            ev["spectrum"] = spectrum
            base = cov_path(a.out, rd)[:-5]
            os.makedirs(os.path.dirname(base), exist_ok=True)
            json.dump(ev, open(base + ".json", "w"), indent=1, ensure_ascii=False)
            for lv in ("L2", "L3"):
                open(f"{base}.{lv}.md", "w").write(render(ev, spectrum, lv))
            n += 1
    print(f"wrote evidence for {n} runs", file=sys.stderr)


if __name__ == "__main__":
    main()
