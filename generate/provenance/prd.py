"""Chapter-2 bullet IDs, including nested bullets, in the selected, frozen PRD."""
import math
import re
from dataclasses import dataclass, field

from .text import terms

_HEAD = re.compile(r"^(#+)\s*(\d+(?:\.\d+)*)\.?\s")
_HEADING = re.compile(r"^(#+)\s+(.+)$")
_NUMBERED_TITLE = re.compile(r"^(\d+)\.\s+\*\*(.+?)\*\*\s*$")
_BULLET = re.compile(r"^(\s*)[-*]\s+(.*)$")


@dataclass
class Item:
    idx: int            # 1-based bullet index within chapter 2 of this PRD
    section: str        # e.g. "2.3"
    text: str
    terms: list = field(default_factory=list)
    ctx_terms: list = field(default_factory=list)   # section heading + parent bullets
    parent: int | None = None

    @property
    def key(self):
        return f"{self.section}-b{self.idx}"


def parse_items(prd_text, *, secondary=False):
    """Chapter-2 bullets with their own terms and context terms.

    Context = the section heading and the parent bullets (by indentation). A
    sub-bullet such as "Basic Tier: 0-5 kilometers" names its subject only in
    its parent ("fare calculation ... fare tiers"), so the context carries it.
    """
    items, section, in_ch2, n = [], None, False, 0
    heading_terms, stack = [], []          # stack of (indent, terms)
    heading_depth, numbered_titles = 0, False
    other = []
    for line in prd_text.splitlines():
        m = _HEAD.match(line)
        if m:
            num = m.group(2)
            in_ch2 = num == "2" or num.startswith("2.")
            heading_depth, numbered_titles = len(m[1]), num == "2"
            section = num
            heading_terms = terms(line[m.end():])
            stack = []
            continue
        # An unnumbered peer/ancestor (e.g. "## Interface Specification")
        # closes the last numbered subsection, even if chapter 3 is absent.
        if (heading := _HEADING.match(line)) and len(heading[1]) <= heading_depth:
            section = heading[2].strip()
            in_ch2, numbered_titles = False, False
            heading_terms, stack = terms(section), []
            continue
        # Some PRDs express subsections as a numbered list of bold titles.
        if numbered_titles and (title := _NUMBERED_TITLE.match(line)):
            section = '2.' + title[1]
            heading_terms, stack = terms(title[2]), []
            continue
        b = _BULLET.match(line)
        if not in_ch2:
            # Preserve chapter-2 numbering and IDF. Extra material can corroborate
            # or contradict a candidate but never competes in the primary ranking.
            if secondary and section and line.strip() and not line.startswith('#'):
                text = (b.group(2) if b else line).strip()
                other.append(Item(0, section, text, terms(text), list(heading_terms)))
            continue
        if b and b.group(2).strip():
            n += 1
            indent = len(b.group(1).replace("\t", "    "))
            while stack and stack[-1][0] >= indent:
                stack.pop()
            text = b.group(2).strip()
            own = terms(text)
            ctx = list(heading_terms)
            for _, t, _ in stack:
                ctx.extend(t)
            items.append(Item(n, section, text, own, ctx, stack[-1][2] if stack else None))
            stack.append((indent, own, n))
    for i, item in enumerate(other, n + 1):
        item.idx = i
    return items + other


def idf(items):
    df = {}
    for it in items:
        for w in set(it.terms) | set(it.ctx_terms):
            df[w] = df.get(w, 0) + 1
    n = len(items)
    return {w: math.log((n + 1) / (c + 0.5)) for w, c in df.items()}
