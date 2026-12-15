"""Conservative, deterministic rule comparisons over the *selected* PRD only."""
from functools import lru_cache
import re

from .text import terms

_NUMBER = r'\d+(?:\.\d+)?'
_UNIT = r'(?:kilomet(?:er|re)s?|km|met(?:er|re)s?|m|minutes?|hours?|seconds?|yuan|%)'
_INTERVAL = re.compile(rf'({_NUMBER})\s*(?:[-–—]|to)\s*({_NUMBER})\s*({_UNIT})\b', re.I)
_QUANTITY = re.compile(rf'({_NUMBER})\s*({_UNIT})\b', re.I)
_RATE = re.compile(rf'\b(?:per|every|each)\s+(?:additional\s+)?({_NUMBER})\s*({_UNIT})\b', re.I)
_THRESHOLD = re.compile(rf'\b(?:over|above|beyond|after|exceeding)\s+({_NUMBER})\s*({_UNIT})\b', re.I)
_OPPOSITES = (('directed', 'undirected'), ('bidirectional', 'unidirectional'),
              ('ascending', 'descending'), ('enabled', 'disabled'), ('allowed', 'forbidden'))


def quantity(number, unit):
    """Comparison key in base units. Values are never substituted into model input."""
    unit = unit.lower().rstrip('s')
    value = float(number)
    if unit.startswith('k'):
        return 'm', value * 1000
    if unit in ('meter', 'metre', 'm'):
        return 'm', value
    if unit in ('hour', 'minute', 'second'):
        return 's', value * {'hour': 3600, 'minute': 60, 'second': 1}[unit]
    return unit, value


@lru_cache(maxsize=2048)
def quantities(text):
    return frozenset(quantity(*m.groups()) for m in _QUANTITY.finditer(text))


def has_rate(text):
    return bool(_RATE.search(text))


def _first(pattern, text):
    match = pattern.search(text)
    return quantity(*match.groups()) if match else None


@lru_cache(maxsize=2048)
def _signature(text):
    # Do not mix rates with example ranges when comparing intervals.
    body = re.split(r'\be\.g\.|\bfor example\b', text.lower())[0]
    ranges = [(quantity(a, u), quantity(b, u)) for a, b, u in _INTERVAL.findall(body)]
    words = set(re.findall('[a-z]+', body))
    return (words, _first(_RATE, body), _first(_THRESHOLD, body), ranges,
            set(re.findall(_NUMBER, body)), set(terms(body)) - {'per', 'meter', 'kilometer', 'yuan'})


def relation(a, b):
    """Return a candidate relationship, not a verdict on which rule is correct."""
    aw, ar, at, ai, an, av = _signature(a.text)
    bw, br, bt, bi, bn, bv = _signature(b.text)
    common = {w for w in (av & bv) if not w[0].isdigit()}
    if not common - {'additional', 'increment', 'every', 'over', 'above'}:
        return None
    for left, right in _OPPOSITES:
        if (left in aw and right in bw) or (right in aw and left in bw):
            return 'opposing terms'
    if len(common) >= 2 and bool({'not', 'never', 'cannot'} & aw) != bool({'not', 'never', 'cannot'} & bw):
        return 'opposing terms'
    if ar or br:
        if not (ar and br and ar[0] == br[0] and at == bt):
            return None
        return 'different rates' if ar != br else 'related rule'
    if ai or bi:
        # Compare the same interval start, never treat adjacent tiers as contradictions.
        for (low, high), (other, end) in ((x, y) for x in ai for y in bi):
            if low == other and high != end:
                return 'different bounds'
        if bool(ai) != bool(bi):
            # A concrete boundary example may be governed by a table in another section.
            point = b if ai else a
            for low, high in ai or bi:
                if low in quantities(point.text) or high in quantities(point.text):
                    return 'related rule'
        if ai and bi and ai == bi:
            v1 = {v for u, v in quantities(a.text) if u == 'yuan'}
            v2 = {v for u, v in quantities(b.text) if u == 'yuan'}
            if v1 and v2 and v1 != v2:
                return 'different values'
            return 'related rule'
        return None
    if an and bn and an != bn and (av - an) == (bv - bn):
        if quantities(a.text) and quantities(a.text) == quantities(b.text):
            return 'related rule'
        if not quantities(a.text) and not quantities(b.text):
            return 'different values'
        if {u for u, _ in quantities(a.text)} == {u for u, _ in quantities(b.text)} and len(quantities(a.text)) == 1:
            return 'different values'
    if len(common) >= 3 and len(common) >= .45 * max(len(av), len(bv)):
        return 'related rule'
    return None


def opposed_subjects(items, all_items):
    """Index common subjects across opposite PRD rules for exact class matches."""
    result = {}
    for a in items:
        for b in all_items:
            if a.section != b.section and relation(a, b) == 'opposing terms':
                result.setdefault(a.idx, set()).update(set(a.terms) & set(b.terms))
    return result


def expand(primary, all_items, by_idx, limit=2):
    """Rank chapter 2 first. Attach up to two contextual links per metric from anywhere."""
    pairs, secondary = [], {}
    seen = set()
    for idx in primary:
        a = by_idx[idx]
        if a.parent and a.parent not in primary:
            parent = by_idx[a.parent]
            if re.search(r'\b(?:rule|boundar\w*|except\w*|must|shall|unless|only|when)\b', parent.text, re.I):
                pairs.append({'a': idx, 'b': a.parent, 'relation': 'parent rule'})
        for b in all_items:
            key = tuple(sorted((idx, b.idx)))
            if idx == b.idx or key in seen:
                continue
            seen.add(key)
            kind = relation(a, b)
            if not kind or (kind == 'related rule' and b.section.split('.')[0] == '2'):
                continue
            pairs.append({'a': idx, 'b': b.idx, 'relation': kind})
    pairs.sort(key=lambda p: (p['relation'] in ('parent rule', 'related rule'),
                              p['relation'] == 'related rule', p['b'] in primary,
                              primary.index(p['a']), p['b']))
    selected = []
    for pair in pairs:
        if any(p['b'] == pair['b'] for p in selected):
            continue
        selected.append(pair)
        if len(selected) == limit:
            break
    for p in selected:
        if p['b'] not in primary:
            b = by_idx[p['b']]
            secondary[b.idx] = {'item': b.idx, 'section': b.section, 'text': b.text}
    return selected, list(secondary.values())
