"""Deterministic search cues over PRD clauses and immutable source excerpts only."""
from collections import defaultdict
import re

from .fragments import list_context
from .sources import index_prd

# No conversion between scales. A shared number without a unit is a weak cue.
_UNITS = {
    'km': 'km kilometer kilometers kilometre kilometres', 'm': 'm meter meters metre metres',
    'h': 'h hr hrs hour hours', 'min': 'min mins minute minutes', 's': 'sec secs second seconds',
    'day': 'day days', 'month': 'month months', 'year': 'year years', 'yuan': 'yuan cny rmb',
    'usd': 'usd dollar dollars', '%': '% percent', 'kg': 'kg kilogram kilograms',
    'mb': 'mb megabyte megabytes', 'gb': 'gb gigabyte gigabytes',
}
_NORMAL = {w:k for k,words in _UNITS.items() for w in words.split()}
_NUM = r'\d+(?:\.\d+)?'
_QUANTITY = re.compile(r'(?<![\w.])(' + _NUM + r')(?:\s*[-–—]\s*(' + _NUM +
                       r'))?\s*(' + '|'.join(_NORMAL) + r')(?!\w)', re.I)
_EXAMPLE = re.compile(r'\b(?:e\.g\.,?|for example[:,]?|examples?:)\s*(.+)', re.I)
_RANGE = re.compile(r'(?<!\w)' + _NUM + r'\s*[-–—]\s*' + _NUM + r'(?:\s*(?:' +
                    '|'.join(_NORMAL) + r')(?!\w))?', re.I)


def quantities(text):
    """Index explicit endpoints separately, so a point can retrieve its enclosing rule."""
    return {(_NORMAL[m[3].lower()], v) for m in _QUANTITY.finditer(text)
            for v in (m[1],m[2]) if v is not None}


def scope_endpoints(text):
    """Only quantities forming a range or threshold, excluding unrelated scalar amounts."""
    return {(_NORMAL[m[3].lower()], v) for m in _QUANTITY.finditer(text)
            if m[2] or re.search(r'\b(?:over|under|above|below|at least|at most|up to)\s*$',
                                 text[:m.start()],re.I)
            for v in (m[1],m[2]) if v is not None}


def _terms(text):
    return set(re.findall(r'[a-z]{4,}', text.lower())) - {
        'with','from','that','this','then','only','have','must','will','should','each','when',
        'example','examples','every','using','over','under','more','than',*_NORMAL}


def evidence_candidates(context):
    """Return leads, never new evidence or automatically populated citations.

    Restrict targets to the editable frontier, but look in both directions along KG
    conflict edges. Only exact original excerpts can be referenced as clauses.
    """
    roots = {ex['evidence_id']:ex['quote'] for src in context.get('root_authorities',[])
             if src['kind']=='requirement' for ex in src['excerpts']}
    index = defaultdict(list)
    for eid,quote in roots.items():
        index[quote].append(eid)
    items = context.get('selected_items',{})
    texts = {r:item['text'] for r,item in items.items()}
    texts.update({r:v if isinstance(v,str) else v['text']
                  for r,v in context.get('reference_items',{}).items()})
    neighbors = defaultdict(set)
    for edge in context.get('conflict_evidence',[]):
        a,b = edge['requirement_id'],edge['other_requirement_id']
        neighbors[a].add(b)
        neighbors[b].add(a)
    facts = {e:(_terms(s), quantities(s), _EXAMPLE.search(s)) for e,s in roots.items()}
    current = index_prd(context['current_prd'],revision_id=0) if context.get('current_prd') else None
    by_start = {item['start']:r for r,item in current.items.items()} if current else {}
    result = {}
    for rid in items:
        group = [rid, *sorted(neighbors[rid])]
        clauses = {r:index[texts[r]] for r in group if r in texts and len(index[texts[r]])==1}
        ids = {e for refs in clauses.values() for e in refs}
        focus = ' '.join(texts[r] for r in group if r in texts)
        words, values = _terms(focus), quantities(focus)
        parents, linked = [], set()
        key=by_start.get(items[rid].get('start'))
        if key and current.items[key]['text']==texts[rid]:
            for owner in list_context(current,key)[-1:]:
                if len(index[owner['text']])==1:
                    parents.extend(index[owner['text']])
        for row in context.get('relation_evidence',[]):
            for a,b in [('source','target'),('target','source')]:
                if row[a]==rid and row.get(b+'_evidence_id') in roots:
                    linked.add(row[b+'_evidence_id'])
        options = []
        target_values = quantities(texts[rid])
        for eid,(terms, nums, example) in facts.items():
            if eid in ids or eid in parents or roots[eid].lstrip().startswith('#'):
                continue
            endpoints = scope_endpoints(roots[eid])
            if (endpoints and not target_values & endpoints
                    and {unit for unit,_ in target_values} & {unit for unit,_ in endpoints}):
                continue
            common, shared = len(words & terms), len(values & nums)
            # A point and its schedule may use different language. Require a
            # matching boundary plus a second shared unit (e.g. price).
            unit_pair = (endpoints & target_values and
                         len({u for u,_ in nums} & {u for u,_ in target_values})>=2)
            if common >= 2 or (shared and (common or example)) or unit_pair:
                options.append((-bool(example), -shared, -common, eid))
        related = [row[-1] for row in sorted(options)[:3]]
        examples = {e:ranges[:4] for e in sorted(ids.union(related))
                    if facts[e][2] and (ranges := _RANGE.findall(facts[e][2][1]))}
        if not neighbors[rid] and not linked and not examples and not context.get('ranking',{}).get(rid,{}).get('value_mismatch_count'):
            continue
        result[rid] = {'clauses':clauses, 'related':related, 'worked_examples':examples}
        # These roles only describe where to look. Citing and validating a
        # number with the proper scope still requires the original excerpt.
        others = (ids | linked | set(related)) - set(clauses.get(rid,())) - set(parents)
        def same_scope(e):
            scope = scope_endpoints(roots[e])
            return bool(facts[e][1]) and (not scope or not target_values or bool(scope & target_values))
        result[rid]['roles'] = {
            'original':clauses.get(rid,[]), 'conditions':parents,
            'values':sorted(e for e in others if same_scope(e)),
            'examples':sorted(e for e in ids.union(others) if facts[e][2]),
            'opponents':sorted(neighbors[rid])}
        if parents:
            result[rid]['governing_context']=parents
            if neighbors[rid]:
                # Put the condition and competing rules side by side, without
                # asserting a verdict or copying the proposed value into a claim.
                leads=parents+[eid for other in sorted(neighbors[rid]) for eid in clauses.get(other,[])]
                result[rid]['rule_excerpts']={e:roots[e] for e in leads[:4] if len(roots[e])<=320}
        if linked-ids-set(parents):
            result[rid]['relation_leads']=sorted(linked-ids-set(parents))
    return result
