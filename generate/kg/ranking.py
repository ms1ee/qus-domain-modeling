"""Ochiai over scored items with observed dispatch or a resolved AST fallback."""
import math
import re
from copy import deepcopy
import networkx as nx
from telemetry import failure_category
from .schema import Diagnostic, validate_top_k


def _module_leaders(graph, paths, observations, rows):
    """Add local evidence without reordering the global spectrum or counting calls as tests."""
    groups, modules = {}, {}
    for path in paths:
        module = graph.nodes[path['symbol_id']].get('module')
        if not module:
            continue
        rid = path['requirement_id']
        groups.setdefault(module, {}).setdefault(rid, set()).add(path['metric_id'])
        modules.setdefault(rid, set()).add(module)
    conflicts, mismatches = {}, {}
    for a,b,edge in graph.edges(data=True):
        if edge['relation']=='conflicts_with':
            conflicts.setdefault(a,set()).add(b)
            conflicts.setdefault(b,set()).add(a)
        elif edge['relation']=='mentions':
            for link in edge.get('anchors',[]):
                if link.get('pair_assessment',{}).get('value_alignment')=='different':
                    mismatches.setdefault(a,set()).add(link['symbol_id'])
    for module, linked in sorted(groups.items()):
        failures = {m for hits in linked.values() for m in hits if observations[m]['status']=='fail'}
        if not failures:
            continue
        scores = {rid:len(hits & failures)/math.sqrt(len(failures)*len(hits))
                  for rid,hits in linked.items() if hits & failures}
        leader = min(scores, key=lambda r: (-scores[r],len(modules[r]),-len(conflicts.get(r,())),
                                            -len(mismatches.get(r,())),r))
        rows[leader].setdefault('module_leads',[]).append(module)
        rows[leader].setdefault('module_scores',{})[module] = scores[leader]
        yield leader


def _review_order(text, row, conflicts, mismatches):
    """Order the already admitted targets. None of these cues are new observations."""
    value = bool(re.search(r'(?<!\w)\d', re.sub(r'^\s*\d+[.)]\s+', '', text)))
    condition = bool(re.search(r'\b(if|when|unless|except|between|over|under|at least|at most|'
                               r'per|every|within|boundary|instead of|only|must not)\b', text, re.I))
    return (not conflicts, -(int(value) + int(condition)), not mismatches,
            len(row['metric_ids']), row['rank'], -len(conflicts), -len(mismatches))


def diagnose(snapshot, validation, *, top_k=3, legacy=False, by_module=True, editor_priority=True):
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
    observations, reachable, observed = {}, {}, {}
    excluded = {'syntax_error', 'import_error', 'collection_error', 'skipped', 'timeout'}
    for node, info in graph.nodes(data=True):
        if info['kind'] != 'metric':
            continue
        metric = node.removeprefix('metric:')
        item = validation.get('items', {}).get(metric)
        reason = None
        actual = info.get('runtime_targets', [])
        if not info['resolved'] and not actual:
            reason = 'unresolved_mapping'
        elif any(c in info.get('runtime_status', '') for c in
                 ('replay_mismatch','workspace_changed','inconsistent_score')):
            reason = 'unreliable_replay'
        elif not item or not item.get('cases'):
            reason = 'missing_execution_result'
        elif any(case.get('status') not in ('pass','fail') or failure_category(case) in excluded
                 for case in item['cases']):
            reason = 'unusable_execution_result'
        observations[metric] = {'usable': reason is None, 'reason': reason,
                                'status': 'pass' if item and item['status'] == 'pass' else 'fail'}
        if not legacy:
            observations[metric].update(method=None if reason else ('runtime' if actual else 'ast'),
                                        ast_resolved=info['resolved'])
        if reason is None:
            reachable[metric] = set(actual) if actual else nx.descendants(calls, node)
            if actual:
                observed[metric] = info['runtime_tests']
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
                base = {'requirement_id':rid, 'metric_id':metric, 'symbol_id':target}
                if metric in observed:
                    for tid,called in observed[metric].items():
                        if target in called:
                            paths.append({**base, 'path':['metric:'+metric,tid,target],
                                          'method':'runtime','lines':called[target]})
                else:
                    paths.append({**base,'path':nx.shortest_path(calls,'metric:'+metric,target)})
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
    if by_module and not legacy:
        for leader in _module_leaders(graph,paths,observations,rows):
            if leader not in selected:
                selected.append(leader)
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
                    conflicts.append({**deepcopy(anchor), **({} if legacy else {'hop':1}), 'method': edge['method'],
                        'diagnostic_only': True, 'prd_hash': snapshot.prd_hash})
    chosen = set(selected) | partners
    if not legacy:
        # Undirected conflict distance from the entire selected set. Freeze the
        # first frontier before expanding so an iteration cannot walk further.
        neighbors = {r:set() for r in chosen}
        different = {r:set() for r in chosen}
        for a,b,edge in graph.edges(data=True):
            if edge['relation']=='mentions' and a in chosen:
                for link in edge.get('anchors',[]):
                    if link.get('pair_assessment',{}).get('value_alignment') == 'different':
                        different[a].add(link['symbol_id'])
            if edge['relation']!='conflicts_with' or a in blocked or b in blocked:
                continue
            for x,y in ((a,b),(b,a)):
                if x in chosen:
                    neighbors[x].add(y)
            if (a in chosen or b in chosen) and a not in selected and b not in selected:
                for anchor in edge.get('anchors',[]):
                    conflicts.append({**deepcopy(anchor),'hop':2,'method':edge['method'],
                                      'diagnostic_only':True,'prd_hash':snapshot.prd_hash})
        def priority_key(r):
            if editor_priority:
                return (*_review_order(graph.nodes[r].get('text',''), rows[r], neighbors[r], different[r]), r)
            return rows[r]['rank'], -len(neighbors[r]), -len(different[r]), r
        priority = sorted(selected, key=priority_key)
        for n,rid in enumerate(priority,1):
            rows[rid].update(priority=n, conflict_count=len(neighbors[rid]),
                             value_mismatch_count=len(different[rid]))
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
                      selection_policy=('global-ties-and-module-leaders-v1' if by_module and not legacy
                                        else 'include-cutoff-ties-v1'),
                      conflict_evidence=conflicts, mapping_evidence=mappings, withheld_targets=withheld)
