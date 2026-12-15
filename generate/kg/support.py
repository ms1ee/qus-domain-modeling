"""Conservative, source-bound prechecks followed by a separate semantic decision."""
from collections import Counter
from decimal import Decimal
import re

from .schema import EvidenceError
from .evidence import _QUANTITY, _NORMAL, _EXAMPLE, _terms
from .fragments import list_context

# Treat a dash between range endpoints as a separator. IDs such as R0026 are not values.
_NUMBER = re.compile(r'(?<![\w.])\d+(?:\.\d+)?')
_DERIVED = re.compile(r'\b(?:generated (?:code|program|domain model)|implementation in the code|'
                      r'(?:match|align with|according to|based on|consistent with) (?:the )?'
                      r'(?:existing |current )?(?:implementation|code|tests?)|'
                      r'test (?:results?|scores?|failures?|expectations?)|unit tests?|pytest)\b',re.I)


def _numbers(text):
    return Counter(Decimal(v) for v in _NUMBER.findall(text))


def numeric_change(document, edit):
    """Show a literal delta for a verifier, never infer the correct value."""
    before = document.items[edit['target_id']]['text'] if edit['op']=='replace_item' else ''
    after = edit['new_text']
    old, new = _numbers(before), _numbers(after)
    if old==new:
        return None
    return {'before':before, 'after':after,
            'removed':[str(n) for n in (old-new).elements()],
            'added':[str(n) for n in (new-old).elements()]}


def _span(source, part):
    return source,part['start'],part['end'],part['quote']


def _amounts(text):
    return {(_NORMAL[m[3].lower()],Decimal(n)) for m in _QUANTITY.finditer(text)
            for n in (m[1],m[2]) if n is not None}


def _in_scope(text,subject,unit):
    # Fallback for prose without an explicit range/value pairing.
    ranges={}
    for m in _QUANTITY.finditer(text):
        dimension=_NORMAL[m[3].lower()]
        if m[2] and dimension!=unit:
            ranges.setdefault(dimension,[]).append((Decimal(m[1]),Decimal(m[2])))
    for dimension,intervals in ranges.items():
        points=[n for u,n in subject if u==dimension]
        if points and not any(lo<=n<=hi for n in points for lo,hi in intervals):
            return False
    return True


def _interval_pairs(text):
    """Extract adjacent (interval, amount) pairs in either order, never across clauses."""
    matches = list(_QUANTITY.finditer(text))
    for first, second in zip(matches, matches[1:]):
        if bool(first[2]) == bool(second[2]):
            continue
        connector = text[first.end():second.start()].strip().lower()
        if first[2] and connector in ('(', ':', '=', 'costs', 'cost', 'at', '→'):
            band, amount = first, second
        elif second[2] and connector in ('for', 'per', 'in'):
            amount, band = first, second
        else:
            continue
        unit, currency = _NORMAL[band[3].lower()], _NORMAL[amount[3].lower()]
        if unit != currency:
            yield ((unit, Decimal(band[1]), Decimal(band[2])), (currency, Decimal(amount[1]))), amount.start()


def _schedule(text):
    return {pair for pair,_ in _interval_pairs(text)}


def _increments(text):
    """Associate the charge with its step, separately from prices of example intervals."""
    quantities=list(_QUANTITY.finditer(text))
    for charge,step in zip(quantities,quantities[1:]):
        if charge[2] or step[2]:
            continue
        connector=' '.join(text[charge.end():step.start()].lower().split())
        if connector not in ('per additional','per extra','incremented for every','for every'):
            continue
        price=(_NORMAL[charge[3].lower()],Decimal(charge[1]))
        width=(_NORMAL[step[3].lower()],Decimal(step[1]))
        if price[0]!=width[0]:
            yield (price,width),(charge.start(),step.start())


def _points(text):
    # Exclude positions, not values. The same amount may also appear in a point claim.
    paired={pos for _,positions in _increments(text) for pos in positions}
    example=_EXAMPLE.search(text)
    if paired and example:
        paired.update(start for _,start in _interval_pairs(text) if start>=example.start(1))
    return {(_NORMAL[m[3].lower()],Decimal(m[1])) for m in _QUANTITY.finditer(text)
            if not m[2] and m.start() not in paired}


def _bind_schedules(before, after, sources, conditions, value_ids):
    """Bind changed facts, including swaps with an unchanged set of numbers."""
    schedules = {eid:_schedule(q) for eid,q in sources.items()}
    matches = {}
    old_rates={rate for rate,_ in _increments(before)}
    for rate in {rate for rate,_ in _increments(after)} - old_rates:
        linked={eid for eid,q in sources.items() if any(pair==rate for pair,_ in _increments(q))}
        if not linked:
            raise EvidenceError('Cite the increment amount and its step together with the correct units')
        for fact in rate:
            matches.setdefault(fact,set()).update(linked)
    for band, price in _schedule(after) - _schedule(before):
        unit, lo, hi = band
        linked = {eid for eid,pairs in schedules.items() if (band,price) in pairs}
        if not linked:
            raise EvidenceError('Cite the changed interval with its associated amount and unit together')
        for fact in ((unit,lo),(unit,hi),price):
            matches.setdefault(fact,set()).update(linked)
    # A statement about a particular point may contain a parenthesized interval too.
    # Its endpoints are not additional independent data points.
    points = _points(after)
    for point_unit, x in points:
        for price in points:
            if price[0] == point_unit:
                continue
            bands = [(eid,lo,hi,p) for eid,pairs in schedules.items()
                     for (u,lo,hi),p in pairs if u==point_unit and p[0]==price[0]]
            if not bands:
                continue
            eligible = [(eid,lo,hi,p) for eid,lo,hi,p in bands if lo<=x<=hi]
            if (not conditions and any(lo==x for _,lo,_,_ in eligible)
                    and any(hi==x for _,_,hi,_ in eligible)
                    and len({p for _,_,_,p in eligible})>1):
                raise EvidenceError('Adjacent ranges need corroboration from the applicable boundary condition')
            if any(lo==x or hi==x for _,lo,hi,_ in eligible):
                rules = ' '.join(sources[eid] for eid in conditions)
                higher = re.search(r'\b(?:next higher|left[- ]closed|right[- ]open)\b',rules,re.I)
                lower = re.search(r'\b(?:next lower|right[- ]closed|left[- ]open)\b',rules,re.I)
                if higher or lower:
                    if higher and lower:
                        raise EvidenceError('Conflicting boundary conditions require corroboration')
                    eligible = [(eid,lo,hi,p) for eid,lo,hi,p in eligible
                                if (x<hi if higher else lo<x)]
            linked = {eid for eid,lo,hi,p in eligible if p==price}
            if not linked:
                raise EvidenceError('Cite the amount for this point in the applicable interval and boundary rule')
            matches.setdefault(price,set()).update(linked)
    for fact, ids in matches.items():
        if fact in value_ids:
            value_ids[fact] = [eid for eid in value_ids[fact] if eid in ids]
    return matches


def _conditions(document,rid,context,sources,disputed):
    parents={p['text'].strip() for p in list_context(document,rid)[-1:]}
    governing = parents.copy()
    for link in context.get('relation_evidence',[]):
        if link['relation']=='applies_to' and link['target']==rid:
            key=link.get('source_evidence_id')
        elif link['relation']=='example_of' and link['source']==rid:
            key=link.get('target_evidence_id')
        else:
            continue
        if key in sources:
            parents.add(sources[key])
    # A list parent may govern a conflicting example. It must still be combined
    # with a DIFFERENT price source and reviewed with every opposing clause.
    return [eid for eid,q in sources.items() if q in ((parents-disputed) | governing)
            and re.search(r'\b(?:boundar\w*|thresholds?|higher|lower|inclusive|exclusive|'
                          r'closed|open|if|when|unless|except|above|below|over|under|at least)\b',q,re.I)]


def _worked_evidence(text, amount):
    example=_EXAMPLE.search(text)
    if not example:
        return False
    unit,value=amount
    return any(_NORMAL[m[3].lower()]==unit and m[2] and Decimal(m[2])-Decimal(m[1])==value
               for m in _QUANTITY.finditer(example[1]))


def _before_only(document,edit,ids,conditions,values):
    """An exact record of the superseded case is not a source for its new value."""
    if edit['op']!='replace_item' or not conditions or len(values)!=1:
        return []
    target=document.items[edit['target_id']]
    old,new=target['text'],edit['new_text']
    if (_EXAMPLE.search(old) or _NUMBER.sub('#',old)!=_NUMBER.sub('#',new)
            or sum(x!=y for x,y in zip(_NUMBER.findall(old),_NUMBER.findall(new)))!=1):
        return []
    old_body=re.sub(r'^\s*(?:[-*+]\s+|\d+[.)]\s+)?','',old).strip()
    for eid,c in zip(ids,edit['citations'],strict=True):
        if (c['source_id']=='prd:initial' and c['sha256']==document.sha256
                and (c['start'],c['end'],c['quote'])==(target['start'],target['end'],old)
                and c['claim'].strip() in (old.strip(),old_body)
                and eid not in conditions and eid not in next(iter(values.values()))):
            return [eid]
    return []


def audit_citations(edits, document, context):
    """Check the actual spans after hash validation, before trusting a verifier verdict."""
    catalog = {_span(src['source_id'],x):x['evidence_id']
               for src in context.get('root_authorities',[]) for x in src['excerpts']}
    if not catalog:
        raise EvidenceError('A verified root evidence catalog is required')
    reviews = []
    for edit in edits:
        rid = edit['target_id']
        before = document.items[rid]['text'] if edit['op']=='replace_item' else ''
        conflicts = {}
        for link in context.get('conflict_evidence',[]):
            a,b = link['requirement_id'],link['other_requirement_id']
            if rid in (a,b):
                other = b if rid == a else a
                conflicts[other] = document.items[other]['text']
        ids, sources = [], {}
        for citation in edit['citations']:
            key = _span(citation['source_id'],citation)
            if _DERIVED.search(citation['claim']):
                raise EvidenceError('Generated implementation or tests cannot support a requirement')
            if key not in catalog:
                raise EvidenceError('Use one exact catalog excerpt per claim, not a whole document or cropped value')
            eid = catalog[key]
            if eid in ids:
                raise EvidenceError('Combine claims using the same evidence ID')
            quote = citation['quote']
            if set(_numbers(citation['claim'])) - set(_numbers(quote)):
                raise EvidenceError(f'{eid} does not state the claimed numeric value')
            if _amounts(citation['claim']) - _amounts(quote):
                raise EvidenceError(f'{eid} does not state the claimed numeric value with that unit')
            quoted_pairs = _schedule(quote)
            if quoted_pairs and _schedule(citation['claim']) - quoted_pairs:
                raise EvidenceError(f'{eid} does not pair the claimed interval and amount')
            ids.append(eid)
            sources[eid] = quote.strip()
        added = _numbers(edit['new_text']) - _numbers(before)
        # Retained values may occur in a different order or appear more often.
        if any(not any(n in _numbers(q) for q in sources.values()) for n in added):
            raise EvidenceError('Every added numeric value must occur explicitly in a cited source')
        subject = _amounts(edit['new_text'])
        changes = subject - _amounts(before)
        value_ids = {amount:[eid for eid,q in sources.items()
                             if amount in _amounts(q) and _in_scope(q,subject,amount[0])]
                     for amount in changes}
        disputed = {s.strip() for s in conflicts.values()} | {before.strip()}
        conditions = _conditions(document,rid,context,sources,disputed)
        bound = _bind_schedules(before,edit['new_text'],sources,conditions,value_ids)
        if not all(value_ids.values()):
            raise EvidenceError('Cite an explicit numeric value with the correct unit and an applicable range')
        if conflicts:
            independent = {eid:q for eid,q in sources.items() if q not in disputed
                           and not q.lstrip().startswith('#') and
                           (_terms(q) & _terms(edit['new_text']) or _EXAMPLE.search(q))}
            # A governing rule may establish which tier applies without repeating
            # its price. Require a separate explicit source for the amount.
            def corroborated(amount):
                return (any(e!=c for e in value_ids[amount] for c in conditions)
                        or any(e in independent for e in value_ids[amount])
                        or any(sources[e] not in disputed for e in bound.get(amount,()))
                        or any(_worked_evidence(q,amount) for q in sources.values()))
            untyped = set(added)-{n for _,n in changes}
            if (not any(q != before.strip() for q in sources.values())
                    or not all(corroborated(a) for a in changes)
                    or any(not any(n in _numbers(q) for q in independent.values()) for n in untyped)
                    or (not added and not changes and not independent and not conditions)):
                raise EvidenceError('Conflict requires independent corroboration for the changed rule '
                                    '(cite the applicable governing condition or a relevant worked example)')
        reviews.append({'citation_ids_in_order':ids,'target_id':rid,'opposing_clauses':conflicts,
                        'before_only_ids':_before_only(document,edit,ids,conditions,value_ids) if conflicts else [],
                        'value_evidence_ids':[eid for eid in ids if any(eid in v for v in value_ids.values())],
                        'condition_evidence_ids':conditions,
                        'added_numbers':sorted(map(str,added))})
    return reviews


def support_issues(check, evidence):
    """A positive verdict alone is insufficient. Fail closed on omissions and foreign IDs."""
    def exact(values, expected):
        return (isinstance(values,list) and all(isinstance(x,str) for x in values)
                and len(values)==len(expected) and set(values)==set(expected))
    ids=evidence['citation_ids_in_order']
    required=[eid for eid in ids if eid not in evidence.get('before_only_ids',[])]
    criteria = {
        'verdict':check['verdict']=='supported',
        'change_kind':check['change_kind'] in ('clarification','correction','addition'),
        'reason':not _DERIVED.search(check['reason']),
        'consistent':check.get('consistent') is True,
        'supporting_ids':bool(required) and (exact(check.get('supporting_ids'),required)
                                            or exact(check.get('supporting_ids'),ids)),
        'checked_conflicts':exact(check.get('checked_conflicts'),evidence['opposing_clauses'])}
    return [key for key,ok in criteria.items() if not ok]


def support_confirmed(check, evidence):
    return not support_issues(check, evidence)


def recheck_reason(check, evidence, change):
    """Only re-open otherwise positive checks with specific, observable omissions."""
    issues=set(support_issues(check,evidence))
    if not issues or issues-{'change_kind','checked_conflicts','supporting_ids'}:
        return None
    reason={}
    if 'change_kind' in issues:
        if check['change_kind']!='no_change' or not change:
            return None
        reason['change_kind']='no_change'
    for field,key,allowed in (
            ('checked_conflicts','missing_conflicts',set(evidence['opposing_clauses'])),
            ('supporting_ids','missing_sources',set(evidence['citation_ids_in_order']))):
        if field not in issues:
            continue
        values=check.get(field,[])
        if (not isinstance(values,list) or not all(isinstance(v,str) for v in values)
                or len(values)!=len(set(values)) or not set(values)<allowed):
            return None
        required = allowed-set(evidence.get('before_only_ids',())) if field=='supporting_ids' else allowed
        if not required-set(values):
            return None
        reason[key]=sorted(required-set(values))
    return reason
