"""Online L3 projection. Only metric → generated symbol → selected PRD paths."""
import time

from .evidence import build_evidence, _locations
from .review import TOP_ITEMS, displayed


def _project(graph, limit):
    """Use the same projection for prompt and exposure counts, even on a context fallback."""
    groups, bullets, files = {}, {}, set()
    if not limit:
        return groups, bullets, []
    for block in graph['failing']:
        links, others = displayed(block, limit)
        rows = []
        for link in links:
            via, idx = link['via'], link['item']
            files.add(via.partition('::')[0])
            bullets[idx] = link
            basis = link['basis']
            if basis == 'coverage' and not link['lines']:
                basis = 'coverage association'
            rows.append(f"{basis} {via}{_locations(link['lines'])} ↔ b{idx}")
        for basis, names in others.items():
            for via in names:
                files.add(via.partition('::')[0])
                lines = block['entrypoints'].get(via, ())
                rows.append(f'{basis} {via}{_locations(lines)}')
        if limit > 1:
            for hint in block['static_helpers']:
                caller, entry, via = hint['caller'], hint['entry'], hint['via']
                edge = f'{entry} ← {caller}' if caller != entry else entry
                files.update(s.partition('::')[0] for s in (entry, caller, via))
                rows.append(f"static call {edge} → {via} (helper body not observed) ↔ b{hint['refs'][0]}")
            for pair in block['related_pairs'] + block['conflict_pairs']:
                # Retrieve both texts. No verdict about which interpretation to implement.
                rows.append(f"PRD b{pair['a']} ↔ b{pair['b']} ({pair['relation']})")
            for link in block['supplements']:
                bullets[link['item']] = link
        if rows:
            groups.setdefault(tuple(rows), []).append(block['metric'])
    return groups, bullets, sorted('src/' + file for file in files)


def render(graph, limit):
    groups, bullets, _ = _project(graph, limit)
    if not groups:
        return ''
    lines = ['Retrieved paths. Coverage uses observed lines. Static links and PRD relations are estimates.']
    for rows, metrics in groups.items():
        lines.append('Metric ' + ', '.join(metrics))
        lines.extend(rows)
    lines.extend(f"§{b['section']} b{i} {b['text']}" for i, b in bullets.items())
    return '\n'.join(lines)


def exposure(graph, limit):
    groups, _, files = _project(graph, limit)
    return sum(map(len, groups.values())), files


def request_evidence(cache, run_dir, benchmark, fixed, validation, validation_round):
    """No previous attempt text, contract diagnoses, rule recommendations or score history."""
    key = validation_round, validation['source_hash']
    built = key not in cache
    start = time.monotonic()
    if built:
        graph = build_evidence(run_dir, benchmark, fixed, validation, validation_round, paths_only=True)
        graph['projection'] = 'paths_only'
        cache[key] = graph
    graph = cache[key]
    views = {}
    for limit in (TOP_ITEMS, 1):
        text = render(graph, limit)
        if text and text not in views.values():
            views[limit] = text
    blocks = graph['failing']
    return graph, views, dict(built=built, seconds=time.monotonic() - start if built else 0.0,
                              validation_round=validation_round, source_hash=key[1], failed_items=len(blocks),
                              linked_items=sum(bool(b['linked_items']) for b in blocks),
                              coverage_items=sum(bool(b['coverage']) for b in blocks),
                              static_items=sum(bool(b['static']) for b in blocks))
