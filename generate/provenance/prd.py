"""Chapter-2 bullet IDs, including nested bullets, in the selected, frozen PRD."""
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


def parse_items(prd_text):
    """Chapter-2 bullets with their own terms and context terms.

    Context = the section heading and the parent bullets (by indentation). A
    sub-bullet such as "Basic Tier: 0-5 kilometers" names its subject only in
    its parent ("fare calculation ... fare tiers"), so the context carries it.
    """
    items, section, in_ch2, n = [], None, False, 0
    heading_terms, stack = [], []          # stack of (indent, terms)
    for line in prd_text.splitlines():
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
    return items


def idf(items):
    df = {}
    for it in items:
        for w in set(it.terms) | set(it.ctx_terms):
            df[w] = df.get(w, 0) + 1
    n = len(items)
    return {w: math.log((n + 1) / (c + 0.5)) for w, c in df.items()}
