"""Ochiai-form ranking over static associations of the current representative."""
import math
from copy import deepcopy
import networkx as nx
from telemetry import failure_category
from .schema import Diagnostic, validate_top_k


def diagnose(snapshot, validation, *, top_k=3):
    validate_top_k(top_k, 3)
    if (validation.get('source_hash') != snapshot.source_hash
            or validation.get('prd_hash', snapshot.prd_hash) != snapshot.prd_hash):
        raise ValueError('KG and validation describe different revisions')
    graph = snapshot.graph
    calls = nx.DiGraph()
    calls.add_nodes_from(graph.nodes)
    for a, b, attrs in graph.edges(data=True):
        if attrs['relation'] in ('contains_test', 'calls', 'invokes'):
            calls.add_edge(a, b)
    observations, reachable = {}, {}
    excluded = {'syntax_error', 'import_error', 'collection_error', 'skipped', 'timeout'}
    for node, info in graph.nodes(data=True):
        if info['kind'] != 'metric':
            continue
        metric = node.removeprefix('metric:')
        item = validation.get('items', {}).get(metric)
        reason = None
        if not info['resolved']:
            reason = 'unresolved_mapping'
        elif not item or not item.get('cases'):
            reason = 'missing_execution_result'
        elif any(case.get('status') not in ('pass','fail') or failure_category(case) in excluded
                 for case in item['cases']):
            reason = 'unusable_execution_result'
        observations[metric] = {'usable': reason is None, 'reason': reason,
                                'status': 'pass' if item and item['status'] == 'pass' else 'fail'}
        if reason is None:
            reachable[metric] = nx.descendants(calls, node)
    failed = sum(o['usable'] and o['status'] == 'fail' for o in observations.values())
    rows, paths = {}, []
    for rid, attrs in graph.nodes(data=True):
        if attrs['kind'] not in ('item', 'section'):
            continue
        targets = set()
        for _, concept, edge in graph.out_edges(rid, data=True):
            if edge['relation'] == 'mentions':
                targets.update(target for _, target, e in graph.out_edges(concept, data=True)
                               if e['relation'] == 'implemented_by')
        hits = {m for m, visited in reachable.items() if targets & visited}
        ef = sum(observations[m]['status'] == 'fail' for m in hits)
        ep, nf = len(hits) - ef, failed - ef
        denominator = math.sqrt((ef + nf) * (ef + ep))
        score = ef / denominator if targets and denominator else None
        reason = 'unlinked_requirement' if not targets else ('zero_denominator' if not denominator else None)
        rows[rid] = {'ef': ef, 'ep': ep, 'nf': nf, 'score': score, 'reason': reason, 'rank': None,
                     'metric_ids': sorted(hits)}
        for metric in sorted(hits):
            for target in sorted(targets & reachable[metric]):
                paths.append({'requirement_id': rid, 'metric_id': metric, 'symbol_id': target,
                              'path': nx.shortest_path(calls, 'metric:' + metric, target)})
    ordered = sorted((r for r in rows if (rows[r]['score'] or 0) > 0),
                     key=lambda r: (-rows[r]['score'], r))
    previous, rank = None, 0
    for position, rid in enumerate(ordered, 1):
        if rows[rid]['score'] != previous:
            rank = position
        rows[rid]['rank'] = rank
        previous = rows[rid]['score']
    selected = ordered[:top_k]
    included = ([r for r in ordered[top_k:] if rows[r]['score'] == rows[selected[-1]]['score']]
              if selected else [])
    selected.extend(included)
    # Keep the observed ranks. A blocked target must not promote a lower ranked substitute.
    blocked = {}
    for candidate in snapshot.review.get('unresolved_candidates', []):
        for key in ('requirement_id', 'other_requirement_id'):
            if key in candidate:
                blocked.setdefault(candidate[key], []).append(candidate['candidate_id'])
    withheld = {rid: blocked[rid] for rid in selected if rid in blocked}
    selected = [rid for rid in selected if rid not in blocked]
    included = [rid for rid in included if rid not in blocked]
    partners = set()
    conflicts = []
    for a, b, edge in graph.edges(data=True):
        if edge['relation'] == 'conflicts_with':
            if a in blocked or b in blocked:
                if a in selected or b in selected:
                    other = b if a in selected else a
                    withheld[other] = blocked[other]
                continue
            if a in selected:
                partners.add(b)
            if b in selected:
                partners.add(a)
            if a in selected or b in selected:
                for anchor in edge.get('anchors', []):
                    conflicts.append({**deepcopy(anchor), 'method': edge['method'],
                        'diagnostic_only': True, 'prd_hash': snapshot.prd_hash})
    chosen = set(selected) | partners
    mappings = []
    for a, _, edge in graph.edges(data=True):
        if a in chosen and edge['relation'] == 'mentions':
            for anchor in edge.get('anchors', []):
                mappings.append({k: deepcopy(v) for k, v in anchor.items() if k in {
                    'requirement_id', 'symbol_id', 'concept', 'pair_assessment'}} |
                    {'method': edge['method'], 'diagnostic_only': True,
                     'prd_hash': snapshot.prd_hash, 'source_hash': snapshot.source_hash})
    return Diagnostic(rows, selected, sorted(partners - set(selected)), observations, paths, [],
                      snapshot.prd_hash, snapshot.source_hash, included_ties=included,
                      conflict_evidence=conflicts, mapping_evidence=mappings, withheld_targets=withheld)
