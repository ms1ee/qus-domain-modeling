"""Per-revision PG links. Only explicitly projected evidence is sent to the model."""
import json
from pathlib import Path
import re
import time

from .code_index import index_tests
from .graph import RunGraph
from .prd import idf, parse_items


TOP_ITEMS = 8
_NUM = re.compile(r"\d+(?:\.\d+)?")


def _conflicts(linked, items_by_idx, I):
    """Pairs of linked items sharing an informative term but stating different numbers."""
    out = []
    ids = [link["item"] for link in linked]
    for i in range(len(ids)):
        for j in range(i + 1, len(ids)):
            a, b = items_by_idx[ids[i]], items_by_idx[ids[j]]
            shared = (set(a.terms) | set(a.ctx_terms)) & (set(b.terms) | set(b.ctx_terms))
            informative = [w for w in shared if not w[0].isdigit() and I.get(w, 0) >= 1.0]
            na, nb = set(_NUM.findall(a.text)), set(_NUM.findall(b.text))
            if informative and na and nb and na != nb:
                out.append({"a": a.idx, "b": b.idx, "shared_terms": sorted(informative)[:5],
                            "numbers_a": sorted(na), "numbers_b": sorted(nb)})
    return out[:3]


def build_evidence(run_dir, benchmark, fixed, validation, validation_round):
    """Build the team PG for a single active evaluation, including non-pass errors."""
    items = parse_items(fixed['prd'])
    by_idx = {it.idx: it for it in items}
    weights = idf(items)
    tests = {}
    for prefix in ('evaluation/tests', 'evaluation'):
        directory = Path(benchmark) / prefix
        if directory.is_dir():
            tests.update(index_tests(directory, prefix))
    domain = None
    if fixed.get('domain_model'):
        try:
            domain = json.loads(fixed['domain_model'])
        except (TypeError, ValueError):
            pass  # The frozen text is still part of the regular modeling prompt.
    # A pytest node can occur in several commands. Observation identity is
    # (metric, case index), while static resolution still uses the pytest node.
    calls = {}
    g = RunGraph(run_dir, items, weights, calls, domain=domain)
    blocks = []
    for mid, metric in validation['items'].items():
        if metric['status'] == 'pass':
            continue
        nodes = []
        for index, case in enumerate(metric['cases']):
            if case['status'] == 'pass':
                continue
            node = (mid, index)
            calls[node] = tests.get(case['node'], ())
            nodes.append(node)
            g.use_coverage(node, case.get('pg_lines', {}))
        strengths = g.reach(nodes)
        linked = []
        for idx in sorted(strengths, key=lambda i: (-strengths[i], i))[:TOP_ITEMS]:
            best = g.explain(nodes, idx, top=1)[0]
            _, node, via, _, shared = best
            linked.append({'item': idx, 'section': by_idx[idx].section, 'text': by_idx[idx].text,
                           'strength': round(strengths[idx], 3), 'via': via, 'shared_terms': shared,
                           'basis': 'coverage' if node in g.observed else 'static'})
        paths = {'coverage': set(), 'static': set()}
        for node in nodes:
            path = paths['coverage' if node in g.observed else 'static']
            path.update(sid for sid in g.reached(node) if g.symbols[sid].kind == 'function')
        blocks.append({'metric': mid, 'coverage': sorted(paths['coverage']),
                       'static': sorted(paths['static'] - paths['coverage']),
                       'linked_items': linked, 'conflict_pairs': _conflicts(linked, by_idx, weights)})
    return {'source_hash': validation['source_hash'], 'validation_round': validation_round,
            'domain_vocabulary': bool(g.domain), 'failing': blocks}


def render(evidence, limit):
    """Only project metric IDs, generated symbols and selected PRD content."""
    lines, bullets, conflicts = [], {}, set()
    for block in evidence['failing']:
        links = block['linked_items'][:limit]
        if not links:
            continue
        lines.append(f"Metric {block['metric']}")
        for basis in ('coverage', 'static'):
            functions = block[basis][:min(6, limit)]
            if functions:
                lines.append(f"  {basis} functions  " + ', '.join(functions))
        for link in links:
            idx = link['item']
            bullets[idx] = f"§{link['section']} b{idx} {link['text']}"
            lines.append(f"  b{idx} <- {link['via']} ({link['basis']}, {link['strength']:.3f}, "
                         + ', '.join(link['shared_terms']) + ')')
        visible = {link['item'] for link in links}
        for pair in block['conflict_pairs']:
            if {pair['a'], pair['b']} <= visible:
                conflicts.add(tuple(sorted((pair['a'], pair['b']))))
    if not lines:
        return ''
    header = ('Review these possible links to the fixed PRD when repairing code. '
              'Strength measures shared terms. Static paths are estimates. '
              'A numeric difference is only a possible conflict.')
    pairs = [f'Possible numeric conflict between b{a} and b{b}' for a, b in sorted(conflicts)]
    return '\n'.join([header, *lines, *bullets.values(), *pairs])


def feedback_views(evidence):
    """Fit at whole link boundaries, with at most one text copy of each PRD bullet."""
    views = {}
    for limit in (TOP_ITEMS, 3, 1):
        text = render(evidence, limit)
        if text and text not in views.values():
            views[limit] = text
    return views


def request_evidence(cache, run_dir, benchmark, fixed, validation, validation_round):
    """The cache belongs to run_trial. A retried response can reuse the active revision."""
    key = (validation_round, validation['source_hash'])
    built = key not in cache
    elapsed = 0.0
    if built:
        start = time.monotonic()
        evidence = build_evidence(run_dir, benchmark, fixed, validation, validation_round)
        cache[key] = evidence, feedback_views(evidence)
        elapsed = time.monotonic() - start
    evidence, views = cache[key]
    blocks = evidence['failing']
    metrics = {'built': built, 'seconds': elapsed, 'validation_round': validation_round,
               'source_hash': key[1], 'failed_items': len(blocks),
               'linked_items': sum(bool(b['linked_items']) for b in blocks),
               'coverage_items': sum(bool(b['coverage']) for b in blocks),
               'static_items': sum(bool(b['static']) for b in blocks)}
    return evidence, views, metrics
