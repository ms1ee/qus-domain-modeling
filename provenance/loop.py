"""KG (provenance graph) evidence for one round of the repair loop (feedback level 3 = level 2 + KG).

Called by generate/generate.py after a round is scored. Inputs are what the loop already wrote:
    rounds/NN/src/          generated code of this round
    rounds/NN/result.json   official scoring of this round (failing items and their pytest nodes)
    <run>/modeling.json     domain model (modeling pipeline only)
    benchmark/<task>/<prd>_PRD.md, benchmark/<task>/evaluation/tests/

Outputs, all under rounds/NN/kg/:
    coverage.json   which functions/constants each pytest node executed (provenance.coverage_run)
    evidence.json   failing item -> executed code -> linked PRD statements (provenance.evidence)
    block.txt       the text appended to the level 2 feedback
    meta.json       timings, sha256 of block.txt, parameters, error if any

The defect log is never read here.
"""
import hashlib
import json
import os
import time
import traceback

from .code_index import index_tests
from .coverage_run import cover_run
from .evidence import build_run_evidence
from .graph import DEFAULTS
from .prd import idf, parse_items

## Rendering limits for the repair prompt (agreed 2026-12-16; conflict pairs off: noisy in #29).
MAX_LINKED = 5      # PRD statements shown per failed item
MAX_CODE = 4        # executed function signatures shown per failed item
MAX_CONSTS = 3      # constant definitions shown per failed item
SHOW_CONFLICTS = False  # "same words, different numbers" statement pairs (heuristic, can be noisy)
COVERAGE_TIMEOUT = 180  # seconds for the coverage re-run of one round

## Name of this level 3 definition, recorded with every run. "kgonly": level 2 + KG evidence only
## (an ablation; the team's LM Studio runner has a richer level 3, kg_policy=pg-3665973-code-repair-v5).
KG_POLICY = "kgonly-v1.1"  # v1.1: timed-out items are included (v1 left them out; kg-1216 used v1)

## every non-passing item, as in the level 2 list of failed items
NOT_PASS = ("fail", "error", "skip", "timeout")

PARAMS = dict(DEFAULTS, reach="coverage", granularity="function")


def _short(text, limit=160):
    text = " ".join(text.split())
    return text if len(text) <= limit else text[:limit - 3] + "..."


def render_block(ev, titles):
    """Level 3 text. Keyed by item title as in level 2: no metric ids, pytest node names or
    failure messages, so level 3 differs from level 2 only by the KG evidence."""
    by_item = {}
    for b in ev["failing"]:
        for l in b["linked_items"]:
            by_item[l["item"]] = l
    out, seen = [], {}
    for b in ev["failing"]:
        title = titles.get(b["metric"], b["metric"])
        key = json.dumps([b["executed"], b["constants"], b["linked_items"]], sort_keys=True)
        if key in seen:  # items that share the same tests get the same trace
            out += ["Failed item: %s" % title, "  Same trace as \"%s\"." % seen[key], ""]
            continue
        seen[key] = title
        out.append("Failed item: %s" % title)
        code = b["executed"][:MAX_CODE] + ["reads " + c for c in b["constants"][:MAX_CONSTS]]
        if code:
            out.append("  Code the tests of this item executed:")
            out += ["    " + _short(c, 200) for c in code]
        else:
            out.append("  Code the tests of this item executed: none recorded (the tests may fail before reaching src/)")
        linked = b["linked_items"][:MAX_LINKED]
        if linked:
            out.append("  PRD statements that share words with that code (link strength; shared words):")
            for l in linked:
                out.append('    §%s "%s" (%.2f; %s)' % (l["section"], _short(l["text"]), l["strength"],
                                                         ", ".join(l["shared_terms"][:6])))
        for c in (b["conflict_pairs"] if SHOW_CONFLICTS else []):
            a, z = by_item.get(c["a"]), by_item.get(c["b"])
            if a and z:
                out.append('  Statements with the same words but different numbers: §%s "%s" vs §%s "%s"'
                           % (a["section"], _short(a["text"], 90), z["section"], _short(z["text"], 90)))
        out.append("")
    return "\n".join(out).rstrip() + "\n"


def kg_round(round_dir, run_dir, task, prd, bench_dir):
    """Build the KG block for a scored round. Returns (block_text or None, meta). Never raises."""
    kg_dir = os.path.join(round_dir, "kg")
    os.makedirs(kg_dir, exist_ok=True)
    meta = {"kg_policy": KG_POLICY, "params": {k: PARAMS[k] for k in sorted(PARAMS)},
            "render": {"max_linked": MAX_LINKED, "max_code": MAX_CODE, "max_consts": MAX_CONSTS,
                       "show_conflicts": SHOW_CONFLICTS}, "coverage_timeout": COVERAGE_TIMEOUT}
    t0 = time.time()
    try:
        cov_file = os.path.join(kg_dir, "coverage.json")
        cov = cover_run(round_dir, bench_dir, cov_file, task=task, timeout=COVERAGE_TIMEOUT)
        meta["coverage"] = {k: v for k, v in cov.items() if k != "run"}
        meta["coverage_seconds"] = round(time.time() - t0, 1)

        items = parse_items(os.path.join(bench_dir, task, "%s_PRD.md" % prd))
        tests = index_tests(os.path.join(bench_dir, task, "evaluation", "tests"))
        ev = build_run_evidence(round_dir, items, idf(items), tests, PARAMS, cov_root=None,
                                cov_file=cov_file, modeling_dir=run_dir,
                                fail_statuses=NOT_PASS)
        with open(os.path.join(kg_dir, "evidence.json"), "w", encoding="utf-8") as f:
            json.dump(ev, f, indent=1, ensure_ascii=False)

        res = json.load(open(os.path.join(round_dir, "result.json"), encoding="utf-8"))
        titles = {m: v.get("title", m) for m, v in res["items"].items()}
        block = render_block(ev, titles)
        with open(os.path.join(kg_dir, "block.txt"), "w", encoding="utf-8") as f:
            f.write(block)
        meta.update(ok=True, used_coverage=ev["used_coverage"], failing_items=len(ev["failing"]),
                    block_chars=len(block), block_sha256=hashlib.sha256(block.encode()).hexdigest())
    except Exception as e:  # the loop must go on; the failure is recorded and counted
        block = None
        meta.update(ok=False, error="%s: %s" % (type(e).__name__, e), traceback=traceback.format_exc())
    meta["seconds"] = round(time.time() - t0, 1)
    with open(os.path.join(kg_dir, "meta.json"), "w", encoding="utf-8") as f:
        json.dump(meta, f, indent=1, ensure_ascii=False)
    return block, meta
