"""Per-revision PG links. Only explicitly projected evidence is sent to the model."""
import json
from pathlib import Path
import time

from .code_index import index_tests
from .graph import RunGraph
from .prd import idf, parse_items
from telemetry import failure_category
from .locations import interface_links
from .relations import expand, opposed_subjects

TOP_ITEMS = 3
BLOCKED = {'syntax_error', 'import_error', 'collection_error'}


def build_evidence(run_dir, benchmark, fixed, validation, validation_round):
    """Build the team PG for a single active evaluation, including non-pass errors."""
    all_items = parse_items(fixed['prd'], secondary=True)
    items = [it for it in all_items if it.section.split('.')[0] == '2']
    by_idx = {it.idx: it for it in all_items}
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
    g = RunGraph(run_dir, items, weights, calls, domain=domain, opposed=opposed_subjects(items, all_items))
    blocks = []
    for mid, metric in validation['items'].items():
        if metric['status'] == 'pass':
            continue
        nodes, failures, categories = [], [], set()
        for index, case in enumerate(metric['cases']):
            if case['status'] == 'pass':
                continue
            category = failure_category(case)
            failures.append(case)
            categories.add(category)
            if category in BLOCKED:
                continue
            node = (mid, index)
            calls[node] = tests.get(case['node'], ())
            nodes.append(node)
            g.use_coverage(node, case.get('pg_lines', {}))
        strengths = g.reach(nodes)
        linked = []
        for idx in sorted(strengths, key=lambda i: (-strengths[i], i))[:5]:
            best = g.explain(nodes, idx, top=1)[0]
            _, node, via, _, shared = best
            linked.append({'item': idx, 'section': by_idx[idx].section, 'text': by_idx[idx].text,
                           'strength': round(strengths[idx], 3), 'via': via, 'shared_terms': shared,
                           'lines': g.executed.get((node, via), []),
                           'basis': 'coverage' if node in g.observed else 'static'})
        paths = {'coverage': set(), 'static': set()}
        for node in nodes:
            path = paths['coverage' if node in g.observed else 'static']
            path.update(sid for sid in g.reached(node) if g.symbols[sid].kind == 'function')
        symbols = {sid for n in nodes for sid in g.reached(n)}
        contracts = interface_links(Path(run_dir) / 'src', fixed.get('interface'), categories, failures, symbols)
        primary = [link['item'] for link in linked[:TOP_ITEMS]]
        pairs, supplements = expand(primary, all_items, by_idx)
        blocks.append({'metric': mid, 'coverage': sorted(paths['coverage']),
                       'static': sorted(paths['static'] - paths['coverage']),
                       'categories': sorted(categories), 'interface_links': contracts,
                       'linked_items': linked, 'supplements': supplements,
                       'conflict_pairs': [p for p in pairs if p['relation'] not in ('related rule', 'parent rule')],
                       'related_pairs': [p for p in pairs if p['relation'] in ('related rule', 'parent rule')]})
    return {'source_hash': validation['source_hash'], 'validation_round': validation_round,
            'domain_vocabulary': bool(g.domain), 'failing': blocks}


def _locations(lines):
    if not lines:
        return ''
    # Keep the input bounded even for long generated functions.
    return ' ' + ','.join(f'L{n}' for n in lines[:12]) + ('…' if len(lines) > 12 else '')


def render(evidence, limit):
    """Expose only previously supplied inputs and paths into the generated source."""
    groups, bullets, pairs = {}, {}, set()
    for block in evidence['failing']:
        rows = []
        for contract in block['interface_links']:
            rows.append('Interface ↔ ' + contract['file'] + ' | ' + ' | '.join(contract['declarations']))
        links = block['linked_items'][:min(limit, TOP_ITEMS)]
        by_path = {}
        for link in links:
            idx = link['item']
            bullets[idx] = link
            path = link['basis'] + ' ' + link['via'] + _locations(link['lines'])
            by_path.setdefault(path, []).append(f"b{idx}")
        for path, ids in by_path.items():
            rows.append(f"{path} ↔ {', '.join(ids)}")
        for basis in ('coverage', 'static'):
            others = [f for f in block[basis] if all(f != link['via'] for link in links)]
            if others and links:
                rows.append(f"Other {basis} functions " + ', '.join(others[:limit]))
        if not rows:
            continue
        if limit > 1:
            for link in block['supplements']:
                bullets[link['item']] = link
            for pair in block['conflict_pairs'] + block['related_pairs']:
                a, b = pair['a'], pair['b']
                kind = pair['relation']
                label = ('Related rule' if kind in ('related rule', 'parent rule') else
                         'Possible conflict' if kind == 'opposing terms' else 'Possible numeric conflict')
                pairs.add(f'{label} between b{a} and b{b} ({kind})')
        groups.setdefault(tuple(rows), []).append(block['metric'])
    if not groups:
        return ''
    lines = ['Check these candidate links against the fixed PRD and Interface. '
             'Static paths are estimates. Conflicting statements are alternatives to check, not corrections.']
    for rows, ids in groups.items():
        lines.append('Metric ' + ', '.join(ids))
        lines.extend(rows)
    lines.extend(f"§{b['section']} b{i} {b['text']}" for i, b in bullets.items())
    return '\n'.join([*lines, *sorted(pairs)])



def feedback_views(evidence):
    """Fit at whole link boundaries, with at most one text copy of each PRD bullet."""
    views = {}
    for limit in (TOP_ITEMS, 1):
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
               'interface_items': sum(bool(b['interface_links']) for b in blocks),
               'linked_items': sum(bool(b['linked_items']) for b in blocks),
               'coverage_items': sum(bool(b['coverage']) for b in blocks),
               'static_items': sum(bool(b['static']) for b in blocks)}
    return evidence, views, metrics
