"""Editor-only projection. Keep original feedback, citation validation and ranking independent."""
from copy import deepcopy
import json

from .schema import EvidenceError, digest


def _reference_root(data, text):
    # The original PRD may be referenced by the current version only while byte-identical.
    for source in data.get('root_authorities', []):
        if source['source_id'] == 'prd:initial' and source['sha256'] == digest(text):
            for part in source['excerpts']:
                if part['start'] == 0 and part['end'] == len(text) and part['quote'] == text:
                    del part['quote']
                    part['quote_ref'] = 'current_prd'


def _segments(text, items):
    segments, cursor = [], 0
    for rid, item in sorted(items.items(), key=lambda row: row[1]['start']):
        start, end = item['start'], item['end']
        if (rid != item['id'] or not cursor <= start < end <= len(text)
                or text[start:end] != item['text']):
            raise EvidenceError('Selected item does not match the current PRD span')
        if start > cursor:
            segments.append(text[cursor:start])
        segments.append({'item_id': rid})
        cursor = end
    if cursor < len(text):
        segments.append(text[cursor:])
    return segments


def _group_paths(paths):
    # Different tests, or different call chains to the same symbol, remain distinct.
    groups = {}
    for path in paths:
        details = {k: v for k, v in path.items() if k != 'requirement_id'}
        key = json.dumps(details, sort_keys=True)
        group = groups.setdefault(key, {**details, 'requirement_ids': []})
        group['requirement_ids'].append(path['requirement_id'])
    return list(groups.values())


def _compact_link(link, items, prd_hash):
    # Retain the model's job/data comparison, scope, value alignment, reasons and guards.
    pair = link.get('pair_assessment', {})
    for key in ('requirement_id','other_requirement_id','symbol_id','verdict','reason'):
        if key in pair and key in link and pair[key] == link[key]:
            del pair[key]
    if 'concept' in link and link['concept'] == pair.get('reason'):
        del link['concept']
        link['concept_ref'] = 'pair_assessment.reason'
    for key, side, quote in [('requirement_id','requirement','prd_quote'),
                             ('other_requirement_id','other_requirement','other_quote')]:
        rid = link.get(key)
        if rid not in items:
            continue
        item = items[rid]
        if link.get(quote) == item['text']:
            del link[quote]
        anchor = link.get('source_anchors', {}).get(side)
        if anchor and anchor.get('quote') == item['text']:
            del anchor['quote']
            anchor['item_id'] = rid
    if link.get('prd_hash') == prd_hash:
        del link['prd_hash']


def compact_edit_context(context):
    data = deepcopy(context)
    if 'selected_items' not in data:
        return data
    text, items = data['current_prd'], data['selected_items']
    if digest(text) != data['expected_prd_hash']:
        raise EvidenceError('Mismatched PRD in editor input')
    _reference_root(data, text)
    spans = {(item['start'],item['end']):rid for rid,item in items.items()}
    for source in data.get('root_authorities',[]):
        if source['source_id'] != 'prd:initial' or source['sha256'] != digest(text):
            continue
        for part in source['excerpts']:
            rid = spans.get((part['start'],part['end']))
            if rid and part.get('quote') == items[rid]['text']:
                part.pop('quote')
                part.update(quote_ref='current_prd',item_id=rid)
            elif rid and part.get('quote_ref') == 'current_prd':
                part['item_id'] = rid
            elif 'quote' in part:
                # The runner alone needs offsets to expand each immutable ID.
                part.pop('start')
                part.pop('end')
    data['current_prd'] = _segments(text, items)
    data['paths'] = _group_paths(data['paths'])
    for item in items.values():
        for citation in item['citations']:
            for key in ('claim','quote'):
                if citation.get(key) == item['text']:
                    del citation[key]
                    citation[key + '_ref'] = 'item.text'
    for link in data['mapping_evidence'] + data['conflict_evidence']:
        _compact_link(link, items, data['expected_prd_hash'])
    if 'reference_items' in data:
        # Preserve full links and artifacts on disk. The editor gets the path
        # and pair findings, never a generated implementation as an authority.
        data.pop('diagnostic_artifacts',None)
        data['mapping_evidence'] = [
            {'requirement_id':link['requirement_id'],'symbol_id':link['symbol_id'],
             'pair_assessment':{k:v for k,v in link.get('pair_assessment',{}).items()
                                if k in ('candidate_id','operation_relation','data_relation','value_alignment')}}
            for link in data['mapping_evidence']]
    return data


def reduce_metadata(data, context):
    """Overflow fallback on a private projection. Keep every pair, claim and path."""
    for link in data.get('conflict_evidence', []):
        # Endpoints already identify the full text under selected_items/reference_items.
        for key in ('source_anchors','prd_quote','other_quote'):
            link.pop(key,None)
        assessment=link.get('pair_assessment',{})
        for row in [assessment,*assessment.get('comparisons',[])]:
            for key in ('protocol','retrieval_score','origins','left_source','right_source'):
                row.pop(key,None)
    text=context['current_prd']
    # Use this shorthand only for an unchanged original document. All gaps, including
    # whitespace, remain literal. Revisions must retain their separate authority text.
    root=next((src for src in context.get('root_authorities',[])
               if src['source_id']=='prd:initial' and src['sha256']==digest(text)),None)
    if not root or 'selected_items' not in data:
        return
    spans={(v['start'],v['end']):rid for rid,v in data['selected_items'].items()}
    segments, cursor = [], 0
    for part in root['excerpts']:
        a,b=part['start'],part['end']
        if not cursor <= a < b <= len(text) or text[a:b]!=part['quote']:
            raise EvidenceError('Root excerpt does not match current PRD')
        if a>cursor:
            segments.append(text[cursor:a])
        rid=spans.get((a,b))
        segments.append({'item_id':rid} if rid else {'root_evidence_id':part['evidence_id']})
        cursor=b
    if cursor<len(text):
        segments.append(text[cursor:])
    if len(json.dumps(segments)) < len(json.dumps(data['current_prd'])):
        data['current_prd']=segments
        data['root_reference_rule']='Each root_evidence_id in current_prd stands for the exact quote of that ID in root_authorities.'


def compact_verification(verification):
    """Reference only exact, validated quotes already present in the independent verifier input."""
    data = deepcopy(verification)
    authorities = {a['source_id']: a for a in data['root_authorities']}
    for edit,review in zip(data['edits'], data['evidence_review'], strict=True):
        for c,eid in zip(edit['citations'],review['citation_ids_in_order'],strict=True):
            c['evidence_id'] = eid
            authority = authorities[c['source_id']]
            for index, part in enumerate(authority['excerpts']):
                if (authority['sha256'] == c['sha256'] and part['start'] <= c['start']
                        and part['end'] >= c['end']
                        and part['quote'][c['start']-part['start']:c['end']-part['start']] == c['quote']):
                    # In a dispute, pair the actual source wording with its ID. The
                    # proposer's free-text claim can describe an entirely different fact.
                    if review['opposing_clauses']:
                        break
                    del c['quote']
                    c['quote_ref'] = {'source_id':c['source_id'],'excerpt_index':index,
                                      'start_in_excerpt':c['start']-part['start'],
                                      'end_in_excerpt':c['end']-part['start']}
                    break
    _reference_root(data, data['current_prd'])
    # Give the reviewer a checklist, never a pre-filled verdict. The audit still
    # compares the response with the original evidence_review held by the caller.
    data['conflicts_to_check'] = [
        {'index':i, 'requirement_id':rid, 'text':text}
        for i,review in enumerate(data['evidence_review'])
        for rid,text in review.pop('opposing_clauses').items()]
    return data
