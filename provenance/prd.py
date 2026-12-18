"""PRD parsing: section-2 bullets are the candidate requirement items.

The defect logs number bullets globally within chapter 2, counting nested
bullets too (benchmark/DEFECTS.md). Items here follow the same rule so that a
bullet can be matched to the log; in defect PRDs the gold items are found by
matching the edited text, because deletions shift later indices.
"""
import json
import math
import re
from dataclasses import dataclass, field

from .text import terms

_HEAD = re.compile(r"^(#+)\s*(\d+(?:\.\d+)*)\.?\s")
_BULLET = re.compile(r"^(\s*)[-*]\s+(.*)$")


@dataclass
class Item:
    idx: int            # 1-based bullet index within chapter 2 of this PRD
    section: str        # e.g. "2.3"
    text: str
    terms: list = field(default_factory=list)
    ctx_terms: list = field(default_factory=list)   # section heading + parent bullets

    @property
    def key(self):
        return f"{self.section}-b{self.idx}"


def split_sentences(text):
    """Sentences of a prose paragraph. A period inside a quoted message ("Permission denied.") or before a
    lower-case word does not end a sentence; this matches the sentence index of the defect logs (task 43)."""
    out, start = [], 0
    for m in re.finditer(r'(?<=[.!?])["\'`)]?\s+', text):
        nxt = text[m.end():m.end() + 1]
        if text[:m.end()].count('"') % 2 == 0 and not nxt.islower():
            out.append(text[start:m.end()].strip())
            start = m.end()
    if text[start:].strip():
        out.append(text[start:].strip())
    return out


def parse_items(path):
    """Chapter-2 bullets with their own terms and context terms.

    Context = the section heading and the parent bullets (by indentation). A
    sub-bullet such as "Basic Tier: 0-5 kilometers" names its subject only in
    its parent ("fare calculation ... fare tiers"), so the context carries it.
    When chapter 2 has no bullets (prose paragraphs, e.g. task 43), its
    sentences are the items instead, as in the defect logs of such PRDs.
    """
    items, section, in_ch2, n = [], None, False, 0
    heading_terms, stack = [], []          # stack of (indent, terms)
    prose = []                             # (section, heading terms, paragraph) for the fallback
    for line in open(path, encoding="utf-8"):
        line = line.rstrip("\n").rstrip("\r")
        m = _HEAD.match(line)
        if m:
            num = m.group(2)
            in_ch2 = num == "2" or num.startswith("2.")
            section = num if in_ch2 else None
            heading_terms = terms(line[m.end():])
            stack = []
            continue
        if not in_ch2:
            continue
        b = _BULLET.match(line)
        if b and b.group(2).strip():
            n += 1
            indent = len(b.group(1).replace("\t", "    "))
            while stack and stack[-1][0] >= indent:
                stack.pop()
            text = b.group(2).strip()
            own = terms(text)
            ctx = list(heading_terms)
            for _, t in stack:
                ctx.extend(t)
            items.append(Item(n, section, text, own, ctx))
            stack.append((indent, own))
        elif line.strip():
            prose.append((section, list(heading_terms), line.strip()))
    if not items:
        for sec, ctx, para in prose:
            for text in split_sentences(para):
                n += 1
                items.append(Item(n, sec, text, terms(text), list(ctx)))
    return items


def idf(items):
    df = {}
    for it in items:
        for w in set(it.terms) | set(it.ctx_terms):
            df[w] = df.get(w, 0) + 1
    n = len(items)
    return {w: math.log((n + 1) / (c + 0.5)) for w, c in df.items()}


def _norm(s):
    return re.sub(r"\s+", " ", re.sub(r"^\s*[-*]\s+", "", s or "")).strip()


def gold_items(items, log_path):
    """Map defect-log edits onto items of the defect PRD.

    Returns a list of dicts: {edit, item_idx or None, deleted, section, targets}.
    For a deleted bullet (``modified`` is null) ``item_idx`` is None; ``neighbors``
    lists the indices of the surviving bullets around the removed one in the
    same section, used only for a separate, looser score.
    """
    log = json.load(open(log_path, encoding="utf-8"))
    by_text = {}
    for it in items:
        by_text.setdefault(_norm(it.text), []).append(it.idx)
    out = []
    for e in log["edits"]:
        tg = e.get("target_metrics") or []
        if isinstance(tg, str):
            tg = json.loads(tg.replace("'", '"'))
        rec = {"bullet_in_log": int(e["bullet"]), "section": e["section"], "targets": tg,
               "deleted": e.get("modified") is None, "item_idx": None, "neighbors": []}
        if not rec["deleted"]:
            cands = by_text.get(_norm(e["modified"]), [])
            if cands:
                rec["item_idx"] = cands[0]
        else:
            # surviving bullets of the same section closest to the removed position
            orig = rec["bullet_in_log"]
            same = [it for it in items if it.section == e["section"]]
            if same:
                # deletions before this one shift indices; use nearest by original order
                same.sort(key=lambda it: abs(it.idx - orig))
                rec["neighbors"] = [it.idx for it in same[:2]]
        out.append(rec)
    return out
