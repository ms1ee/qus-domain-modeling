"""Relate inspected Python operations to public rules without deciding the intended answer."""
from collections import defaultdict
import re

from .implementation import SourceIndex
from .relations import _direction, _signature, quantities, quantity, rate_quantity
from .text import terms

TOP_ITEMS = 3
_UNITS = re.compile(r'\bin\s+(kilomet(?:er|re)s?|km|met(?:er|re)s?|m|seconds?|minutes?|hours?)\b', re.I)
_OPEN = re.compile(r'left.closed|right.open|next higher (?:price )?(?:tier|bracket)', re.I)
_NEGATIVE = re.compile(r'\b(?:never|except|not|unless|cannot|without)\b', re.I)


def _scale(via, interface, parameter):
    name = via.split('::')[-1].split('.')[-1]
    specs = set()
    for row in interface.splitlines():
        declaration = re.search(r'\b' + re.escape(name) + r'\s*\(([^)]*)\)', row)
        if not declaration:
            continue
        for match in _UNITS.finditer(row):
            if ',' in declaration[1] and not re.search(r'\b' + re.escape(parameter) + r'\s*$', row[:match.start()]):
                continue
            specs.add(quantity(1, match[1]))
    return next(iter(specs)) if len(specs) == 1 else None


def _context(pair, other):
    return {clue['supports'] for clue in pair.get('context', [])} == {other}


def _choices(kind, value, pairs, items, scale):
    for pair in pairs:
        a, b = (items[pair[k]] for k in ('a','b'))
        refs = [a.idx, b.idx, *(c['source'] for c in pair.get('context', []))]
        left, right = _signature(a.text), _signature(b.text)
        if kind == 'direction' and pair['relation'] == 'opposing terms':
            sides = [_direction(v[0]) for v in (left, right)]
            if set(sides) != {0, 1} or value != 'forward':
                continue
            current, other = (a, b) if sides[0] == 0 else (b, a)
            yield ('both', refs, _context(pair, other.idx),
                   f'forward insertion in this method fits b{current.idx}. Check callers for reverse insertion '
                   f'and compare bidirectional traversal in b{other.idx}.')
        elif kind == 'rate' and scale and pair['relation'] == 'different rates':
            if left[1][0] != scale[0]:
                continue
            rates = [s[1][1] / scale[1] for s in (left, right)]
            if value not in rates:
                continue
            pos = rates.index(value)
            curr, other = ((a, b), (b, a))[pos]
            supported = _context(pair, other.idx)
            if _context(pair, curr.idx):
                continue  # The current width already matches the corroborating observation.
            alt = rates[1 - pos]
            yield (alt, refs, supported,
                   f'divisor {value:g} matches b{curr.idx}. Compare b{other.idx} '
                   f'({alt:g} in the input unit) after checking the units of the operand.')


def _local(kind, slot, value, linked, items, scale):
    if kind in ('boundary', 'rounding', 'offset'):
        if not scale or (kind != 'offset' and value not in ('lower', 'after')):
            return
        if kind == 'boundary':
            field, number = slot.rsplit(':', 1)
            point = (scale[0], float(number) * scale[1])
            anchors = [a for a in linked if point in quantities(a.text) or
                       any(point in interval for interval in _signature(a.text)[3])]
        else:
            anchors = [a for a in linked if _signature(a.text)[1] and _signature(a.text)[1][0] == scale[0]]
        if kind == 'offset':
            for a in anchors:
                start = _signature(a.text)[2]
                if start and start[0] == scale[0] and value != start[1] / scale[1]:
                    target = start[1] / scale[1]
                    yield (target, [a.idx], True, f'subtracts {value:g} before division. Compare the '
                           f'threshold {target:g} in the input unit. Verify any deliberate boundary adjustment.')
            return
        for a in anchors:
            rule = next((it for it in items.values() if it.section == a.section and _OPEN.search(it.text)
                         and not _NEGATIVE.search(it.text)), None)
            if not rule:
                continue
            if kind == 'boundary':
                yield ('upper', [a.idx, rule.idx], True,
                       f'{field} at {number} stays on the lower side. Check strict vs inclusive '
                       f'comparison under b{rule.idx}, including conflicting point examples.')
            else:
                yield ('at', [a.idx, rule.idx], True,
                       f'ceiling steps increase just after exact multiples, including zero. '
                       f'Compare a step at each boundary under b{rule.idx}. Check the base offset and fractional rounding.')
            return
        return

    if kind == 'transition':
        field, before = slot.split(':')
        for a in linked:
            match = re.search(r'\((\d{1,9})\)\s*(?:→|->)\s*[^():]+\((\d{1,9})\)', a.text)
            if (match and match[1] == before and int(match[2]) != value and
                    (field in a.ctx_terms or 'transition' in a.ctx_terms or 'state' in a.ctx_terms)):
                yield (int(match[2]), [a.idx], False, f'{field} changes from {before} to {value}. '
                       'Compare the condition and destination of this transition.')
        return
    if kind == 'filter':
        refs = [a for a in items.values() if a.section.split('.')[0] == '2' and
                _mentions(slot, a) and not re.search(r'\b(?:never|not|unless|without)\b', a.text, re.I)]
        keep = next((a for a in refs if re.search(r'\bremain eligible\b', a.text, re.I)), None)
        drop = next((a for a in refs if re.search(r'\bexclud(?:e|es|ing)\b', a.text, re.I)), None)
        if keep and drop and (keep in linked or drop in linked):
            target = 'include' if value == 'exclude' else 'exclude'
            yield (target, [keep.idx, drop.idx], False, f'{slot} membership filter uses {value}. '
                   'Check whether exclusions, ordering or exceptions apply on this path.')
            return
    for a in linked:
        text = a.text.lower()
        words = set(a.terms)
        if _NEGATIVE.search(text):
            continue
        if not set(terms(slot)) or not set(terms(slot)) <= words:
            continue
        if kind == 'priority' and value > 0 and re.search(r'\b(?:fewest|least|minimum)\b', text):
            yield (0, [a.idx], False, f'count of {slot} is key {value+1} in the minimum. '
                   'Check the primary criterion and tie-break order.')
        elif kind == 'ordering':
            order = set(re.findall(r'\b(?:ascending|descending)\b', text))
            if len(order) == 1 and value not in order:
                opposed = [it.idx for it in items.values() if _mentions(slot, it)
                           and re.search(r'\b' + value + r'\b', it.text, re.I)]
                yield (order.pop(), [a.idx, *opposed[:1]], not opposed,
                       f'{slot} ordered {value}. Review the sort direction.')
        elif kind == 'filter' and value == 'include' and re.search(r'\bexclud(?:e|es|ing)\b', text):
            yield ('exclude', [a.idx], True, f'filter keeps members of {slot}. Review the exclusion predicate.')
        elif kind == 'state':
            match = re.search(r'\b' + slot + r'\s*(?:to|=)\s*(\d{1,9})\b', text)
            if match and int(match[1]) != value and len(re.findall(r'\d+', text)) == 1:
                yield (int(match[1]), [a.idx], True, f'{slot} assigned {value}. Review this transition.')


def _mentions(slot, item):
    tokens = set(terms(slot))
    return tokens and all(any(t == w or (len(t) >= 5 and t[:5] == w[:5]) for w in item.terms)
                          for t in tokens)


def _option(slot, items):
    for item in items.values():
        if not re.search(r'configur|option|setting|--', item.text, re.I):
            continue
        if _mentions(slot, item):
            return item.idx
    return None


def inspect(block, index, hits, items, interface):
    """Inspect functions reached by this metric. Suppress guesses on unrelated code."""
    if not block['linked_items']:
        return []
    anchors = [items[row['item']] for row in block['linked_items'][:TOP_ITEMS]]
    rates = {rate_quantity(a.text) for a in anchors + [items[s['item']] for s in block['supplements']]}
    paths = set(block['coverage'] + block['static'])
    reviews = []
    for via, facts in sorted(index.facts.items()):
        if via not in paths and not any(p.startswith(via.split('::')[0] + '::') for p in paths):
            continue
        for (kind, slot), (value, line) in sorted(facts.items()):
            if kind == 'option':
                idx = _option(slot, items)
                if value or not idx:
                    continue
                options = [(True, [idx], False, f'public option {slot} declared with no direct .{slot} read '
                            'in this module. Check consumers and other modules.')]
                basis = 'module scan'
            else:
                if via not in paths or (via in hits and line not in hits[via]):
                    continue
                basis = 'coverage' if via in hits else 'static'
                scale = None
                if kind in ('rate', 'boundary', 'rounding', 'offset'):
                    scale = _scale(via, interface or '', slot.split(':')[0])
                    if not scale:
                        continue
                    if kind in ('rounding', 'offset'):
                        rate = facts.get(('rate', slot))
                        if not rate or (scale[0], rate[0] * scale[1]) not in rates:
                            continue
                if kind in ('direction', 'rate'):
                    options = list(_choices(kind, value, block['conflict_pairs'], items, scale))
                else:
                    options = list(_local(kind, slot, value, anchors, items, scale))
            if not options:
                continue
            target, refs, recommend, detail = options[0]
            if len({o[0] for o in options}) > 1:
                recommend = False
            reviews.append(dict(via=via, kind=kind, slot=slot, line=line, value=value, target=target,
                                refs=sorted(set(refs)), recommend=recommend, detail=detail,
                                basis=basis, streak=1))
    return reviews


def key(check):
    return check['via'], check['kind'], check['slot']


def _findings(block):
    for link in block.get('interface_links', []):
        for check in link.get('findings', []):
            yield (link['file'], check['kind'], check['detail'], check.get('statement')), check


def set_streaks(graph, last):
    """Only the immediately preceding active evaluation can extend a streak."""
    previous = {b['metric']: b for b in last['failing']} if last else {}
    for block in graph['failing']:
        old = previous.get(block['metric'])
        same_failure = old and old['categories'] == block['categories']
        issues = dict(_findings(old)) if same_failure else {}
        for k, finding in _findings(block):
            finding['streak'] = 1 + issues.get(k, {}).get('streak', 0)
        if not same_failure:
            continue
        prior = {key(c): c for c in old['reviews']}
        for c in block['reviews']:
            match = prior.get(key(c))
            if match and match['value'] == c['value']:
                c['streak'] = match['streak'] + 1


def grouped(graph):
    groups = defaultdict(list)
    for block in graph['failing']:
        for c in block.get('reviews', []):
            groups[key(c)].append((block['metric'], c))
    return groups


def _recommend(group):
    return all(row['recommend'] and row['target'] == group[0][1]['target'] for _, row in group)


def _observed_attempts(records):
    # Track actual evaluated operations, including discarded candidates. A
    # rejected response or an unobserved operation is never marked as tried.
    seen = {}
    for record in records:
        for op in record.get('kg_effect', {}).get('patterns', []):
            if op['after'] is not None:
                seen[key(op), op['after']] = record
    return seen


def review_lines(graph, focus=True, records=(), offset=0):
    """One priority, then the rest of the evidence. No scores or test internals."""
    lines = []
    tried = _observed_attempts(records)
    def rank(group):
        c = group[0][1]
        return (not _recommend(group), (key(c), c['target']) in tried, -len(group),
                -max(row['streak'] for _, row in group), key(c))
    for group in sorted(grouped(graph).values(), key=rank):
        mid, c = max(group, key=lambda row: row[1]['streak'])
        streak = c['streak']
        ids = ', '.join(m for m, _ in group)
        refs = ', '.join(f'b{i}' for i in sorted({i for _, row in group for i in row['refs']}))
        basis = ', '.join(sorted({row['basis'] for _, row in group}))
        intro = 'Review first' if not lines and focus else 'Also review'
        prompt = f"{intro} | {c['via']} L{c['line']} ({basis}) | Metric {ids} | {refs} | {c['detail']}"
        if streak >= 2:
            prompt += f" Repeated for {mid} in {streak} consecutive evaluations."
        if streak >= 3:
            prompt += ' Recheck unchanged logic, even if other lines changed.'
        if _recommend(group):
            prior = tried.get((key(c), c['target']))
            if prior:
                outcome = 'rolled back' if prior.get('rollback_to_round') is not None else 'evaluated'
                prompt += (f" Alternative observed in request {prior['round'] + offset} ({outcome})."
                           " Check interactions before trying it again.")
            elif streak >= 2:
                prompt += ' No observed trial of this alternative in measured edits.'
                if streak >= 4:
                    prompt += ' Prioritize a different interpretation.'
                prompt += ' If supported, change the operation itself and check its callers.'
            else:
                prompt += ' Consider the alternative.'
        lines.append(prompt)
    if lines:
        lines.insert(0, 'Implementation hypotheses only. Preserve passing behavior. '
                     'Use alternatives only if supported by the full PRD.')
    return lines


def displayed(block, limit):
    links = block['linked_items'][:min(limit, TOP_ITEMS)]
    others = {}
    if links or block.get('entrypoints'):
        selected = {link['via'] for link in links}
        for basis in ('coverage', 'static'):
            extra = [f for f in block[basis] if f not in selected
                     and (links or f in block['entrypoints'])][:limit]
            if extra:
                others[basis] = extra
    return links, others


def compare_revision(graph, limit, root, interface=''):
    """Count delivered, identifiable operations once before rollback. Report unknowns separately."""
    candidate = SourceIndex(root, interface, hashes_only=graph.get('projection') == 'paths_only')
    functions, changes = set(), []
    groups = grouped(graph) if limit > 1 else {}
    if limit:
        for block in graph['failing']:
            links, more = displayed(block, limit)
            functions.update(l['via'] for l in links)
            functions.update(x for names in more.values() for x in names)
            if limit > 1:
                for hint in block.get('static_helpers', []):
                    functions.update((hint['entry'], hint['caller'], hint['via']))
        functions.update(k[0] for k in groups)
    hashes = graph['function_hashes']
    comparable = sorted(functions.intersection(hashes, candidate.hashes))
    changed = [f for f in comparable if hashes[f] != candidate.hashes[f]]
    passing = sorted(set(graph.get('passing_functions', {})).intersection(hashes, candidate.hashes))
    changed_passing = [f for f in passing if hashes[f] != candidate.hashes[f]]
    for (via, kind, slot), group in groups.items():
        check = group[0][1]
        after = candidate.facts.get(via, {}).get((kind, slot))
        value = after[0] if after is not None else None
        changes.append(dict(via=via, kind=kind, slot=slot, before=check['value'], after=value,
                            metrics=[mid for mid, _ in group], target=check['target'],
                            recommended=_recommend(group),
                            matches_target=value is not None and value == check['target']))
    known = [d for d in changes if d['after'] is not None]
    offers = [d for d in changes if d['recommended']]
    verifiable = [d for d in known if d['recommended'] or d['kind'] == 'option']
    return (dict(function_comparisons=len(comparable), function_changes=len(changed),
                 passing_function_comparisons=len(passing), passing_function_changes=len(changed_passing),
                 pattern_comparisons=len(known), pattern_changes=sum(d['before'] != d['after'] for d in known),
                 mismatch_comparisons=len(verifiable), mismatch_resolutions=sum(d['matches_target'] for d in verifiable),
                 alternative_offers=len(offers), alternative_adoptions=sum(d['matches_target'] for d in offers),
                 pattern_unknowns=len(changes) - len(known)),
            dict(functions=comparable, changed_functions=changed, patterns=changes,
                 passing_functions=passing, changed_passing_functions=changed_passing))


def repair_focus(evidence, records, offset=0, max_repairs=None):
    """Describe observed changes, including discarded edits. Do not count format retries as attempts."""
    charged = [r for r in records if r.get('counts_as_repair')]
    lines = []
    if charged:
        last = charged[-1]
        n = last['round'] + offset
        effect = last.get('kg_effect', {})
        failed = {block['metric'] for block in evidence['failing']}
        if last.get('repeat_of_round') is not None:
            earlier = last['repeat_of_round'] + offset
            lines.append(f'Request {n} repeated the full source of request {earlier}. '
                         'Try a materially different change to a supported cause.')
        if last.get('rollback_to_round') is not None:
            lost = ', '.join(effect.get('regressed', []))
            lines.append(f'Request {n} was rolled back' + (f' after losing {lost}' if lost else '') +
                         '. Work from the restored code and isolate the change.')
        if changed := effect.get('changed_passing_functions'):
            if effect.get('regressed'):
                lines.append('Previously passing paths changed in the same candidate that lost metrics. '
                             'Recheck ' + ', '.join(changed[:3]) + '.')
        relevant = {link['via'] for block in evidence['failing'] for link in block['linked_items'][:3]}
        comparable = relevant.intersection(effect.get('functions', []))
        if comparable and not comparable.intersection(effect.get('changed_functions', [])):
            lines.append(f'Request {n} changed files but left these candidate definitions unchanged: '
                         + ', '.join(sorted(comparable)[:3]) + '. Check the actual operation and its inputs.')
        unchanged = {op['via'] for op in effect.get('patterns', [])
                     if op['after'] is not None and op['after'] == op['before']
                     and failed.intersection(op.get('metrics', ()))}
        if unchanged:
            lines.append('The observed operation stayed the same in ' + ', '.join(sorted(unchanged)[:3])
                         + '. Changing unrelated statements did not address it.')
        if len(charged) >= 2:
            prior = [r.get('kg_effect', {}) for r in charged[-2:]]
            persistent = failed.intersection(*(set(row.get('persistent', [])) for row in prior))
            if persistent:
                lines.append('Still failing in the last two candidates: ' + ', '.join(sorted(persistent))
                             + '. Reconsider the underlying assumption and check an untried alternative.')
    if max_repairs and len(charged) + 1 == max_repairs:
        lines.append('Last repair step. Prioritize the strongest supported shared issue. '
                     'Avoid unrelated rewrites and preserve working paths.')
    return lines
