"""Clarification channel for the repair loop (--clarify). DRAFT oracle rule, see ORACLE_RULE.

In a repair turn the model may ask the product owner about a requirement it believes is defective:
    <clarify section="2.3">question</clarify>
At most MAX_QUESTIONS per round are answered. The simulated product owner knows the original PRD:
it answers from the defect log (benchmark/<task>/<prd>_defect_log.json), which is the only place the
log is read outside scoring. The answer is the original text of the edit the question refers to;
any other question gets "stands as written". The vanilla PRD has no log, so every answer is
"stands as written" (false alarms are counted in the analysis).
"""
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from provenance.text import terms  # same tokenizer as the provenance graph

ORACLE_RULE = "clarify-draft-v1"
MAX_QUESTIONS = 1
MIN_SHARED = 2          # shared informative terms with an edit in the cited section
MIN_SHARED_NOSEC = 3    # when the question cites no section of chapter 2

CLARIFY = re.compile(r'<clarify(?:\s+section="([^"]*)")?\s*>(.*?)</clarify>', re.DOTALL)


def extract_questions(response):
    return [{"section": (s or "").strip().lstrip("§").strip(), "text": " ".join(q.split())}
            for s, q in CLARIFY.findall(response)]


def load_edits(bench_dir, task, prd):
    if not prd.endswith("_defect"):
        return []
    path = os.path.join(bench_dir, task, "%s_log.json" % prd)
    log = json.load(open(path, encoding="utf-8"))
    return log["edits"]


def _section_match(cited, section):
    return bool(cited) and (cited == section or cited.startswith(section + "."))


def answer(question, edits):
    """Returns (answer text, matched edit or None, shared terms)."""
    q = set(terms(question["text"]))
    best, best_shared = None, []
    for e in edits:
        edit_terms = set(terms(e["original"] or "")) | set(terms(e["modified"] or ""))
        shared = sorted(q & edit_terms)
        need = MIN_SHARED if _section_match(question["section"], e["section"]) else MIN_SHARED_NOSEC
        if len(shared) >= need and len(shared) > len(best_shared):
            best, best_shared = e, shared
    if best is None:
        sec = "§%s " % question["section"] if question["section"] else ""
        return "The product owner says the PRD statement %sstands as written." % sec, None, []
    return ('The product owner says the intended requirement in §%s is: "%s"'
            % (best["section"], " ".join(best["original"].split())), best, best_shared)


def clarify_round(response, edits, round_dir):
    """Answer the questions of one repair response; writes rounds/NN/clarify.json. Returns (text or None, record)."""
    qs = extract_questions(response)
    rec = {"oracle_rule": ORACLE_RULE, "asked": len(qs), "answered": []}
    lines = []
    for q in qs[:MAX_QUESTIONS]:
        text, e, shared = answer(q, edits)
        rec["answered"].append({"question": q, "answer": text, "shared_terms": shared,
                                "matched_edit": None if e is None else
                                {"section": e["section"], "bullet": e["bullet"], "deletion": e["modified"] is None}})
        lines.append('Answer to your question about §%s: %s' % (q["section"] or "?", text))
    if len(qs) > MAX_QUESTIONS:
        lines.append("Only %d question per round is answered." % MAX_QUESTIONS)
    if qs:
        with open(os.path.join(round_dir, "clarify.json"), "w", encoding="utf-8") as f:
            json.dump(rec, f, indent=1, ensure_ascii=False)
    return ("\n".join(lines) if lines else None), rec
