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
_EXCEPTION = re.compile(r'\b(?:fallback|except\w*|instead|unless|otherwise|even if|only if)\b', re.I)
_NEGATED = {'not', 'never', 'cannot'}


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


def rate_quantity(text):
    return _signature(text)[1]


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


def _opposite(a, b, aw, bw):
    """Treat a reversed predicate as a candidate only within a comparable scope."""
    if (aw | bw) & _NEGATED:
        if bool(aw & _NEGATED) == bool(bw & _NEGATED):
            return False
        def predicate(text):
            return re.sub(r'\b(?:do|does|can|not|never|cannot|must|shall|should)\b', ' ', text.casefold())
        left, right = [re.findall(r'\w+', predicate(t)) for t in (a.text, b.text)]
        return left == right and len(left) >= 2
    for left, right in _OPPOSITES:
        if (left in aw and right in bw) or (right in aw and left in bw):
            if {left, right} <= aw or {left, right} <= bw:
                continue
            if left in ('directed', 'bidirectional'):
                # Architecture and functional descriptions of a graph often differ in length.
                return True
            def subject(text):
                return re.findall(r'\w+', re.sub(rf'\b(?:{left}|{right})\b', '', text.casefold()))
            if subject(a.text) == subject(b.text):
                return True
    return False


def _local_subject(a, b, common, shorter):
    """Weak context edge for nearby rules, never a conflict or a ranking boost."""
    if a.section != b.section or a.parent != b.parent or len(common) < 2:
        return False
    if len(common) >= 3 and 3 * len(common) >= shorter:
        return True
    if len(common) == 2 and not a.parent and 2 * len(common) < shorter:
        return False
    def phrases(words):
        return {(x, y) for x, y in zip(words, words[1:]) if x != y and x in common and y in common}
    return bool(phrases(a.terms) & phrases(b.terms))


def relation(a, b):
    """Return a candidate relationship, not a verdict on which rule is correct."""
    aw, ar, at, ai, an, av = _signature(a.text)
    bw, br, bt, bi, bn, bv = _signature(b.text)
    common = {w for w in (av & bv) if not w[0].isdigit()}
    if not common - {'additional', 'increment', 'every', 'over', 'above'}:
        return None
    if _opposite(a, b, aw, bw):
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
    if (a.section == b.section and len(common) >= 2 and
            (_EXCEPTION.search(b.text) or _EXCEPTION.search(a.text))):
        return 'related rule'
    if _local_subject(a, b, common, min(len(av), len(bv))):
        return 'related rule'
    if len(common) >= 3 and len(common) >= .45 * max(len(av), len(bv)):
        return 'related rule'
    return None


def _class_context(primary, all_items, owners):
    """An explicit contrast about a covered method's owner can add context, never a score."""
    subjects = [s for owner in sorted(owners) if (s := set(terms(owner)))]
    if not subjects:
        return []
    for a in all_items:
        if a.section.split('.')[0] != '2' or a.idx in primary:
            continue
        matched = [s for s in subjects if s <= set(a.terms)]
        if not matched:
            continue
        aw = _signature(a.text)[0]
        for b in all_items:
            if a.section == b.section or b.idx in primary or not any(s <= set(b.terms) for s in matched):
                continue
            bw = _signature(b.text)[0]
            if _opposite(a, b, aw, bw):
                return [{'a': a.idx, 'b': b.idx, 'relation': 'opposing terms'}]
    return []


def _example_rate(text):
    """Require consecutive equal-width example bands, starting at the stated threshold."""
    body = re.split(r'\be\.g\.|\bfor example\b', text, maxsplit=1, flags=re.I)
    if len(body) < 2:
        return None
    bounds = [(quantity(a, u), quantity(b, u)) for a, b, u in _INTERVAL.findall(body[1])]
    if len(bounds) < 2 or bounds[0][0] != _first(_THRESHOLD, body[0]):
        return None
    if any(hi != lo for (_, hi), (lo, _) in zip(bounds, bounds[1:])):
        return None
    widths = {(lo[0], hi[1] - lo[1]) for lo, hi in bounds}
    return widths.pop() if len(widths) == 1 else None


_POLARITIES = (('directed', 'unidirectional'), ('undirected', 'bidirectional'))


def _direction(words):
    if words & {'not', 'never', 'cannot', 'no'}:
        return None
    found = [i for i, aliases in enumerate(_POLARITIES) if words.intersection(aliases)]
    return found[0] if len(found) == 1 else None


def _comparisons(a, b, kind, all_items):
    """One contextual observation per side. No votes from duplicate rules."""
    aw, ar, at, ai, _, av = _signature(a.text)
    bw, br, _, bi, _, bv = _signature(b.text)
    observations = {}
    def observe(source, side, reason):
        if side is None:
            return
        match, other = ((a, b), (b, a))[side]
        observations.setdefault(match.idx, {'source': source.idx, 'supports': match.idx,
                                            'against': other.idx, 'reason': reason})

    if kind == 'different rates':
        for source in (a, b):
            rate = _example_rate(source.text)
            if rate in (ar, br):
                observe(source, (ar, br).index(rate), 'example range widths')
    directions = (_direction(aw), _direction(bw))
    for candidate in all_items:
        if candidate.idx in (a.idx, b.idx) or len(observations) == 2:
            continue
        cw, cr, ct, ci, cn, cv = _signature(candidate.text)
        if cw & {'not', 'never', 'cannot', 'no'}:
            continue
        if kind == 'opposing terms' and set(directions) == {0, 1}:
            direction = _direction(cw)
            shared = cv & (av | bv) - {'direct', 'directed', 'undirect', 'undirected',
                                      'bidirectional', 'unidirectional', 'only', 'each'}
            if direction is not None and shared and any(not w[0].isdigit() for w in shared):
                observe(candidate, directions.index(direction), 'direction terminology')
        elif kind == 'different rates' and at and ct == at and cr in (ar, br):
            if (cv & av & bv) - {'additional', 'increment', 'every', 'over', 'above'} - cn:
                if cw != aw and cw != bw:
                    observe(candidate, (ar, br).index(cr), 'same threshold and rate')
        elif kind == 'different bounds' and ci and (cv & (av | bv)) - cn:
            matching = [bool(set(ci) & (set(own) - set(other))) for own, other in ((ai, bi), (bi, ai))]
            if sum(matching) == 1 and cw != aw and cw != bw:
                observe(candidate, matching.index(True), 'matching interval')
    return list(observations.values())


def expand(primary, all_items, by_idx, limit=2, *, owners=(), compare=True):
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
            if idx == b.idx or key in seen or a.text.casefold() == b.text.casefold():
                continue
            seen.add(key)
            kind = relation(a, b)
            if not kind or (kind == 'related rule' and b.section.split('.')[0] == '2'
                            and (a.section != b.section or b.idx in primary)):
                continue
            pairs.append({'a': idx, 'b': b.idx, 'relation': kind})
    pairs.sort(key=lambda p: (p['relation'] in ('parent rule', 'related rule'),
                              p['relation'] == 'related rule', p['b'] in primary,
                              by_idx[p['b']].section != by_idx[p['a']].section,
                              not _EXCEPTION.search(by_idx[p['b']].text),
                              primary.index(p['a']), p['b']))
    if len(pairs) < limit:
        pairs.extend(_class_context(primary, all_items, owners))
    selected = []
    for pair in pairs:
        if any(p['b'] == pair['b'] for p in selected):
            continue
        selected.append(pair)
        if len(selected) == limit:
            break
    for p in selected:
        if compare and p['relation'] in ('different rates', 'opposing terms', 'different bounds'):
            p['context'] = _comparisons(by_idx[p['a']], by_idx[p['b']], p['relation'], all_items)
        for idx in [p['a'], p['b'], *(entry['source'] for entry in p.get('context', []))]:
            if idx not in primary:
                b = by_idx[idx]
                secondary[b.idx] = {'item': b.idx, 'section': b.section, 'text': b.text}
    return selected, list(secondary.values())
