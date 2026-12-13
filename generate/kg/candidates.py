"""Outcome-blind candidates; retrieval is a hypothesis, never a graph edge."""
from collections import Counter
import math
import re
from .fragments import fragment_view, list_context

RETRIEVAL_POLICY = 'prd-neighbors-v1'
NEIGHBORS = 2
LOCAL_WINDOW = 2
HEADING_WEIGHT = 0.25
STOP = set(('a an the and or of to in on at for by with from is are be as this that these those '
            'it its each all can must should shall will using use system support provide implement '
            'def self return import none true false if else elif class pass str int float list dict').split())


def _tokens(text):
    text = re.sub(r'([a-z])([A-Z])', r'\1 \2', text)
    words = re.findall(r'[A-Za-z][A-Za-z0-9]*', text.lower())
    return [w[:-1] if len(w) > 4 and w.endswith('s') else w
            for w in words if w not in STOP and len(w) > 1]


def requirement_view(document, rid):
    item = document.items[rid]
    return fragment_view({'id': rid, 'text': item['text'], 'start': item['start'], 'end': item['end'],
            'parent_heading': document.items.get(item['parent_id'], {}).get('text', ''),
            'list_context': list_context(document, rid)})


def conflict_candidates(document):
    items = {rid: item for rid, item in document.items.items() if item['kind'] == 'item'}
    body = {rid: Counter(_tokens(item['text'])) for rid, item in items.items()}
    counts = {rid: Counter(words) for rid, words in body.items()}
    for rid in counts:
        for term, n in Counter(_tokens(requirement_view(document, rid)['parent_heading'])).items():
            counts[rid][term] += HEADING_WEIGHT * n
    df = Counter(term for row in counts.values() for term in row)
    idf = {term: math.log((len(items) + 1) / (n + 1)) + 1 for term, n in df.items()}
    vectors = {rid: {t: n * idf[t] for t, n in row.items()} for rid, row in counts.items()}
    norms = {rid: math.sqrt(sum(n*n for n in row.values())) for rid, row in vectors.items()}
    pairs = {}
    for rid, vector in vectors.items():
        ranked = []
        for other, row in vectors.items():
            if rid == other or not (body[rid].keys() & body[other].keys()):
                continue
            denominator = norms[rid] * norms[other]
            score = sum(n * row.get(t, 0) for t, n in vector.items()) / denominator if denominator else 0
            if score > 0:
                ranked.append((other, score))
        for other, score in sorted(ranked, key=lambda x: (-x[1], x[0]))[:NEIGHBORS]:
            pairs[tuple(sorted((rid, other)))] = score
    candidates = [dict(candidate_id=f'C{i:04d}', requirement_id=pair[0],
                       other_requirement_id=pair[1], retrieval_score=score)
                  for i, (pair, score) in enumerate(sorted(pairs.items(), key=lambda x: (-x[1], x[0])), 1)]
    return {'policy': RETRIEVAL_POLICY, 'prd_hash': document.sha256,
            'neighbors_per_item': NEIGHBORS, 'heading_weight': HEADING_WEIGHT,
            'candidates': candidates, 'possible_pair_count': len(items) * (len(items) - 1) // 2,
            'unreviewed_requirements': sorted(set(items) - {rid for pair in pairs for rid in pair}),
            'exhaustive': len(pairs) == len(items) * (len(items) - 1) // 2}


def mapping_candidates(document, proposals, neighbors):
    """Keep all full-PRD proposals and add one-hop neighbors, regardless of verdict.

    No code/requirement top-N pruning. Expansion does not recursively amplify new
    model judgments. Candidate IDs and origin records are fixed before review.
    """
    adjacency = {}
    for pair in neighbors['candidates']:
        a, b = pair['requirement_id'], pair['other_requirement_id']
        adjacency.setdefault(a, set()).add(b)
        adjacency.setdefault(b, set()).add(a)
    origins = {}
    sections = {}
    for item in document.items.values():
        if item['kind'] == 'item' and item['parent_id']:
            sections.setdefault(item['parent_id'], []).append(item['id'])
    local = {}
    for items in sections.values():
        for i, rid in enumerate(items):
            local[rid] = set(items[max(0, i - LOCAL_WINDOW):i + LOCAL_WINDOW + 1]) - {rid}
    for link in proposals:
        rid, sid = link['requirement_id'], link['symbol_id']
        origins.setdefault((rid, sid), set()).add('full_prd_proposal')
        adjacent = set(adjacency.get(rid, ()))
        if document.items[rid]['kind'] == 'section':
            adjacent.update(item['id'] for item in document.items.values() if item['parent_id'] == rid
                            and item['kind'] == 'item')
        for other in adjacent:
            origins.setdefault((other, sid), set()).add('neighbor_of:' + rid)
        for other in local.get(rid, ()):
            origins.setdefault((other, sid), set()).add('local_context_of:' + rid)
    candidates = [dict(candidate_id=f'M{i:04d}', requirement_id=rid, symbol_id=sid,
                       origins=sorted(origin))
                  for i, ((rid, sid), origin) in enumerate(sorted(origins.items()), 1)]
    return {'policy': 'full-prd-proposals-plus-neighbors-v2', 'prd_hash': document.sha256,
            'local_window_per_side': LOCAL_WINDOW,
            'candidates': candidates, 'exhaustive': False,
            'unreviewed_requirements': sorted(rid for rid, item in document.items.items()
                if item['kind'] == 'item' and rid not in {key[0] for key in origins})}
