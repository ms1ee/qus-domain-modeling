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
    return data


def compact_verification(verification):
    """Reference only exact, validated quotes already present in the independent verifier input."""
    data = deepcopy(verification)
    authorities = {a['source_id']: a for a in data['root_authorities']}
    for edit in data['edits']:
        for c in edit['citations']:
            authority = authorities[c['source_id']]
            for index, part in enumerate(authority['excerpts']):
                if (authority['sha256'] == c['sha256'] and part['start'] == c['start']
                        and part['end'] == c['end'] and part['quote'] == c['quote']):
                    del c['quote']
                    c['quote_ref'] = {'source_id': c['source_id'], 'excerpt_index': index}
                    break
    _reference_root(data, data['current_prd'])
    return data
