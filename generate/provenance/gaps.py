"""Possible specification gaps grounded in the selected document and observed code only."""
import re

from .relations import _INTERVAL, quantity
from .text import terms


def _attribute_gaps(owner, assigned, items):
    # A class that lists a field but omits it in its initialization clause.
    context = set(terms(owner))
    if not context:
        return
    relevant = [it for it in items if context <= set(it.terms + it.ctx_terms)]
    initial = [i for i in relevant if re.search(r'\b(initial|default|starting)\b', i.text, re.I)]
    fields = [i for i in relevant if re.search(r'\b(attributes?|fields?|properties)\b', i.text, re.I)]
    for attr in sorted(assigned):
        if attr in ('id', owner.lower() + '_id') or attr.startswith('_') or not attr.isidentifier():
            continue
        pattern = re.compile(r'(?<!\w)' + re.escape(attr) + r'(?!\w)', re.I)
        aliases = ('position', 'coordinates', 'location') if attr in ('x', 'y') else ()
        if any(pattern.search(it.text) or any(a in it.text.lower() for a in aliases) for it in initial):
            continue
        for clause in fields:
            if pattern.search(clause.text) and initial:
                subject = f'{owner} coordinates' if aliases else f'{owner}.{attr}'
                yield ('initial_attribute', [initial[0].idx, clause.idx],
                       f'Field information for {subject} appears in the field list but lacks an explicit value '
                       'in the linked initialization clauses. Verify the default against available rules.')
                break


def _range_gaps(items, anchor):
    # Look for intervals present elsewhere in a related section, absent from a tier table.
    if not re.search(r'\b(?:ranges?|brackets?|tiers?|bands?)\s*:', anchor.text, re.I):
        return
    rows = [it for it in items if it.section == anchor.section and it.parent == anchor.parent]
    bounds = [(quantity(a, u), quantity(b, u)) for it in rows for a, b, u in _INTERVAL.findall(it.text)]
    if not bounds:
        return
    low = min(a for a, _ in bounds)
    subject = set(anchor.terms + anchor.ctx_terms) - {'meter', 'kilometer', 'yuan', 'tier', 'second'}
    for it in items:
        if it.section == anchor.section or not any(w.isalpha() and w in subject for w in it.terms):
            continue
        for a, b, unit in _INTERVAL.findall(it.text):
            start, end = quantity(a, unit), quantity(b, unit)
            if start[0] == low[0] and start < low and end == low:
                yield ('range', [anchor.idx, it.idx],
                       'The local range list starts above an adjacent interval documented elsewhere. '
                       'Check coverage of both ranges and their common boundary.')
                return


def _transitions(items, anchor):
    if not anchor.parent or 'transition' not in anchor.ctx_terms:
        return
    arrows = []
    for it in items:
        if it.parent == anchor.parent:
            match = re.search(r'\((\d+)\)\s*(?:→|->)\s*[^():]+\((\d+)\)', it.text)
            if match:
                arrows.append((it.idx, *match.groups()))
    starts = {a for _, a, _ in arrows}
    ends = {b for _, _, b in arrows}
    if len(arrows) >= 2 and starts & ends and starts - ends and ends - starts:
        yield ('transition', [i for i, _, _ in arrows][:4],
               'The listed transitions leave a state without a listed successor and another without '
               'a predecessor. Check lifecycle boundaries and whether terminal states are intentional.')


def _csv_schema(items, interface):
    """Identify a visible export contract with no recognizable column list."""
    exports = [it for it in items if 'csv' in it.terms and 'export' in it.terms + it.ctx_terms]
    if not exports:
        return
    schema = re.compile(r'\b(?:csv\s*[(\[:]|(?:csv\s+)?(?:headers?|columns?|fields?)\s*(?:are|include|[:=(]))'
                        r'|\bcsv\b[^.\n]*\w+\s*,\s*\w+', re.I)
    if any(schema.search(it.text) for it in items) or schema.search(interface or ''):
        return
    yield ('csv_schema', [exports[0].idx],
           'The CSV export clause does not show an explicit column list. Check header, field order and '
           'format against the available public rules. Treat unspecified fields as uncertain.')


def candidates(graph, nodes, linked, items, interface):
    """Use only covered bodies. Absence in a local clause does not prove a defect."""
    hits = {sid for node in nodes for sid in graph.observed.get(node, ())
            if (node, sid) in graph.executed}
    if not hits:
        return []
    by_id = {it.idx: it for it in items}
    found = {}

    def add(via, rows):
        for kind, refs, detail in rows:
            found.setdefault((kind, detail), dict(kind=kind, refs=refs, detail=detail, via=via))

    for sid in sorted(hits):
        qualified = sid.split('::', 1)[1]
        if not qualified.endswith('.__init__'):
            symbol = graph.symbols[sid]
            subject = set(terms(symbol.name))
            if 'export' in subject and 'csv' in symbol.vocab:
                add(sid, _csv_schema(items, interface))
            if subject:
                for it in items:
                    if subject <= set(it.ctx_terms) and _INTERVAL.search(it.text):
                        add(sid, _range_gaps(items, it))
            if 'state' in symbol.vocab:
                for it in items:
                    if 'transition' in it.ctx_terms and 'state' in it.ctx_terms:
                        actor = set(terms(qualified.split('.')[0]))
                        if actor.intersection(it.ctx_terms):
                            add(sid, _transitions(items, it))
            if re.search(r'(?:calculat|estimat|comput)', symbol.name, re.I):
                words = set(terms(symbol.name)) - set(terms('calculate estimate compute'))
                if len(words) >= 2:
                    for it in items:
                        if words <= set(it.terms) and len(it.terms) <= len(words) + 1 and not any(
                                words <= set(other.terms) and re.search(r'\d|\bper\b', other.text)
                                for other in items):
                            add(sid, [('calculation', [it.idx],
                                 'A computed output is named without a visible formula or rate in the matching '
                                 'clauses. Check units and available input rules before assuming a constant.')])
            continue
        owner = qualified.rsplit('.', 2)[-2]
        if not re.search(r'\b' + re.escape(owner) + r'\s*\(', interface or ''):
            continue
        symbol = graph.symbols[sid]
        assigned = {attr for n in nodes for line in graph.executed.get((n, sid), ())
                    for attr in symbol.assignments.get(line, ())}
        add(sid, _attribute_gaps(owner, assigned, items))
    for link in linked:
        sid = link['via']
        if sid not in hits:
            continue
        it = by_id[link['item']]
        if _INTERVAL.search(it.text):
            add(sid, _range_gaps(items, it))
        if (re.search(r'\b(?:closest|nearest)\b', it.text, re.I)
                and not any(re.search(r'\b(?:euclidean|manhattan|squared|metric|norm)\b', other.text, re.I)
                            for other in items if other.section == it.section)):
            add(sid, [('selection', [it.idx], 'The local proximity rule names no distance measure. '
                       'Check related distance and coordinate rules before choosing an interpretation.')])
    return list(found.values())[:3]
