#!/usr/bin/env python3
"""Read-only, post-experiment scoring. No imports from this module in generation."""
import argparse
from collections import defaultdict
import json
from pathlib import Path
import re
from statistics import mean
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'generate'))
from provenance.prd import parse_items


def read(path):
    return json.loads(path.read_text(encoding='utf-8'))


def targets(benchmark, trial, identity):
    """Use edited text within its section. Deletions shift all later bullet indices."""
    if identity['prd'] == 'vanilla':
        return {}, set()
    folder = benchmark / identity['task']
    selected = (folder / (identity['prd'] + '_PRD.md')).read_text(encoding='utf-8')
    if selected != read(trial / 'inputs.json')['prd']:
        raise ValueError(f'PRD changed since generation: {trial}')
    items = parse_items(selected)
    labels = read(folder / (identity['prd'] + '_log.json'))
    gold, deleted = defaultdict(set), set()
    for edit in labels['edits']:
        if not edit['modified']:
            deleted.update(edit['target_metrics'])
            continue
        text = re.sub(r'^[-*]\s+', '', edit['modified'].strip())
        ids = [i.idx for i in items if i.section == edit['section'] and i.text == text]
        if len(ids) != 1:
            raise ValueError(f'Ambiguous or missing edited text in {folder}, bullet {edit["bullet"]}')
        for metric in edit['target_metrics']:
            gold[metric].add(ids[0])
    return gold, deleted


def score(trial, benchmark):
    state = read(trial / 'run.json')
    identity = state['identity']
    if identity.get('feedback_level') != 3 or state['status'] not in ('passed', 'repair_limit', 'response_retry_limit', 'unscored_initial'):
        raise ValueError(f'Expected a finished Level 3 trial: {trial}')
    gold, deleted = targets(benchmark, trial, identity)
    sections = defaultdict(set)
    if deleted:
        for edit in read(benchmark / identity['task'] / (identity['prd'] + '_log.json'))['edits']:
            if not edit['modified']:
                for metric in edit['target_metrics']:
                    sections[metric].add(edit['section'])
    row = {**identity, **{f'{name}@{k}': None for name in ('hit', 'precision', 'recall') for k in (1, 3, 5)},
           **{f'linked_hit@{k}': None for k in (1, 3, 5)},
           'mrr': None, 'ranked': 0, 'linked_ranked': 0, 'flagged_targets': 0,
           'gap_alerts': 0, 'deleted_alerts': 0, 'deleted_section_matches': 0,
           'non_deleted_observations': 0, 'non_deleted_alerts': 0,
           'deleted_only': 0, 'no_target': 0, 'conflict_candidates': 0,
           'kg_input_tokens': state.get('kg_input_tokens')}
    scores = defaultdict(list)
    attempts = fixed = 0
    for record in state['rounds']:
        meta = record.get('kg')
        if not meta:
            continue
        number = record['round']
        graph = read(trial / 'rounds' / f'{number:03d}' / 'kg.json')
        if (graph['source_hash'] != meta['source_hash']
                or graph['validation_round'] != meta['validation_round']
                or state['rounds'][number - 1]['active_source_hash'] != meta['source_hash']):
            raise ValueError(f'Invalid graph source at {trial} round {number}')
        failed = {b['metric'] for b in graph['failing']}
        if record['evaluation_executed']:
            # Candidate, before any score rollback. Count evaluated revisions only.
            attempts += len(failed)
            fixed += len(failed - set(record['failed_items']))
        if not meta['built']:
            continue
        candidates = set()
        for block in graph['failing']:
            metric = block['metric']
            candidates.update(tuple(sorted((p['a'], p['b']))) for p in block['conflict_pairs'])
            expected = gold.get(metric)
            gaps = block.get('possible_gaps', [])
            row['gap_alerts'] += int(bool(gaps))
            if not expected and metric in deleted:
                row['deleted_alerts'] += int(bool(gaps))
                refs = {idx for gap in gaps for idx in gap['refs']}
                row['deleted_section_matches'] += int(any(
                    item['item'] in refs and item['section'] in sections[metric]
                    for item in graph.get('review_items', [])))
            elif metric not in deleted:
                row['non_deleted_observations'] += 1
                row['non_deleted_alerts'] += int(bool(gaps))
            if not expected:
                row['deleted_only' if metric in deleted else 'no_target'] += 1
                continue
            ranked = [v['item'] for v in block['linked_items']]
            row['ranked'] += 1
            row['linked_ranked'] += int(bool(ranked))
            for k in (1, 3, 5):
                hits = len(expected.intersection(ranked[:k]))
                scores[f'hit@{k}'].append(int(hits > 0))
                if ranked:
                    scores[f'linked_hit@{k}'].append(int(hits > 0))
                scores[f'precision@{k}'].append(hits / k)
                scores[f'recall@{k}'].append(hits / len(expected))
            # This proxy measures overlap with an edit, not whether the pair contradicts.
            if any({p['a'], p['b']} & expected for p in block['conflict_pairs']):
                row['flagged_targets'] += 1
            scores['mrr'].append(next((1 / i for i, v in enumerate(ranked, 1) if v in expected), 0))
        row['conflict_candidates'] += len(candidates)
    row.update({key: mean(values) for key, values in scores.items()})
    for field, denominator in [('deleted_alerts', 'deleted_only'), ('deleted_section_matches', 'deleted_only'),
                               ('non_deleted_alerts', 'non_deleted_observations')]:
        row[field + '_rate'] = row[field] / row[denominator] if row[denominator] else None
    row.update(item_repairs=fixed, item_opportunities=attempts,
               item_repair_rate=(fixed / attempts if attempts else None))
    return row


def report(target, benchmark):
    target = Path(target)
    if (target / 'run.json').is_file():
        trials = [target]
    elif (target / 'manifest.json').is_file():
        plan = read(target / 'manifest.json')
        trials = [target.parent.parent / model / target.name / f"{task}-{plan['prd']}-{pipeline}-iter-{i}"
                  for model in plan['models'] for task in plan['projects'] for pipeline in plan['pipelines']
                  for i in range(plan['iters'])]
    else:
        raise ValueError('Supply a trial directory or output/batches/<run>')
    return {'trials': [score(trial, Path(benchmark)) for trial in trials]}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('target', type=Path)
    parser.add_argument('--benchmark', type=Path, default=ROOT / 'benchmark')
    args = parser.parse_args()
    print(json.dumps(report(args.target, args.benchmark), ensure_ascii=False, indent=2))
