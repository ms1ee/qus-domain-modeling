#!/usr/bin/env python3
"""Compare completed L3 batches with their recorded L2 sources, offline."""
import argparse
import csv
from itertools import product
import json
from pathlib import Path
import re
from statistics import mean

from provenance_report import ROOT, read, score
from telemetry import TERMINAL_RESULTS, TOKEN_FIELDS, usage_totals

KEYS = ('model', 'task', 'prd', 'pipeline', 'seed')


def at_budget(state, budget):
    """Keep the active score after rollback. Include retries inside this budget."""
    if state['status'] not in TERMINAL_RESULTS:
        raise ValueError('Trial is not complete')
    initial = state['rounds'][state['initial_round']]
    repairs = [r for r in state['rounds'] if 0 < r['budget_round'] <= budget]
    charged = sum(r['counts_as_repair'] for r in repairs)
    if charged < budget and state['status'] == 'repair_limit':
        raise ValueError('Trial ended before the comparison budget')
    usage = usage_totals([r.get('usage') or {} for r in repairs])
    return {
        'passed': (repairs[-1] if repairs else initial)['active_passed'],
        'repairs': charged, 'requests': len(repairs),
        'seconds': initial['validation_seconds'] + sum(r['elapsed_seconds'] for r in repairs),
        'missing_usage': usage['token_usage_missing_requests'],
        **{k + suffix: usage[k + suffix] for k in TOKEN_FIELDS for suffix in ('', '_known')},
    }


def _prompt_match(prior, trial, original_round):
    """Only remove PG and normalize the disclosed repair limit in this offline check."""
    def prompt(folder, number):
        path = folder / 'rounds' / f'{number:03d}' / 'prompt.txt'
        if not path.is_file():
            return None
        text = re.sub(r'(?m)^(Code request round \d+; repair limit )\d+\.$',
                      r'\g<1>N.', path.read_text(encoding='utf-8'), count=1)
        return re.sub(r'\n\n<Provenance>\n.*?\n</Provenance>(?=\n\n<RepairHistory>)', '', text,
                      count=1, flags=re.S)
    before, after = prompt(prior, original_round + 1), prompt(trial, 1)
    return None if before is None or after is None else before == after


def _compare(trial, benchmark, expected):
    state = read(trial / 'run.json')
    ident = state['identity']
    key = tuple(ident[k] for k in KEYS)
    if key != expected or ident.get('initial_mode') != 'level2':
        raise ValueError(f'Unexpected trial identity at {trial}')
    model, task, prd, pipeline, seed = key
    candidates = []
    for path in (trial.parent.parent / state['initial_batch']).glob(f'{task}-{prd}-{pipeline}-iter-*/run.json'):
        baseline = read(path)
        if tuple(baseline['identity'][k] for k in KEYS) == key and baseline['identity']['feedback_level'] == 2:
            candidates.append((path.parent, baseline))
    if len(candidates) != 1:
        raise ValueError(f'Expected one Level 2 source for {key}')
    prior, old = candidates[0]
    first = old['rounds'][old['initial_round']]
    if (old['initial_round'] != state['initial_source_round']
            or first['source_hash'] != state['initial_source_hash']
            or first['source_hash'] != state['rounds'][0]['source_hash']
            or old['total'] != state['total'] or old['initial_passed'] != state['initial_passed']
            or not state['initial_item_recheck_match'] or not state['initial_recheck_match']
            or read(prior / 'inputs.json') != read(trial / 'inputs.json')):
        raise ValueError(f'Unmatched initial code, evaluation or inputs for {key}')
    budget = state['max_repairs']
    l2, l3 = at_budget(old, budget), at_budget(state, budget)
    if state['final_passed'] != l3['passed']:
        raise ValueError(f'Inconsistent final score for {key}')
    total = state['total']
    return {
        **score(trial, benchmark), 'batch': trial.parent.name, 'initial_batch': state['initial_batch'],
        'status': state['status'], 'budget': budget, 'baseline_limit': old['max_repairs'],
        'l2_test_timezone': old.get('test_timezone'), 'l3_test_timezone': state.get('test_timezone'),
        'initial_passed': state['initial_passed'], 'total': total,
        'first_prompt_match': _prompt_match(prior, trial, old['initial_round']),
        'initial_rejections': old['initial_round'],
        **{f'l2_{k}': v for k, v in l2.items()}, **{f'l3_{k}': v for k, v in l3.items()},
        'delta_pp': 100 * (l3['passed'] - l2['passed']) / total,
        **{k: v for k, v in state.items() if k.startswith('kg_')},
    }


def aggregate(rows):
    """Macro average of trial scores. An unavailable ranking has no denominator."""
    out = {'pairs': len(rows),
           'improved': sum(r['delta_pp'] > 0 for r in rows),
           'unchanged': sum(r['delta_pp'] == 0 for r in rows),
           'worse': sum(r['delta_pp'] < 0 for r in rows),
           'delta_pp': mean(r['delta_pp'] for r in rows),
           'prompt_mismatches': sum(r['first_prompt_match'] is False for r in rows),
           'prompt_unavailable': sum(r['first_prompt_match'] is None for r in rows),
           'ranked_trials': sum(r['ranked'] > 0 for r in rows),
           'deleted_only': sum(r['deleted_only'] for r in rows)}
    for level in ('initial', 'l2', 'l3'):
        out[level + '_rate'] = mean(r[level + '_passed'] / r['total'] for r in rows)
    for level in ('l2', 'l3'):
        for field in ('requests', 'seconds', 'missing_usage', 'input_tokens_known',
                      'output_tokens_known', 'reasoning_tokens_known'):
            name = level + '_' + field
            out[name] = sum(r[name] for r in rows)
    for name in ('hit@3', 'linked_hit@3', 'mrr', 'kg_feedback_rate', 'kg_blocker_resolution_rate',
                 'kg_alternative_adoption_rate', 'kg_regression_rate', 'kg_passing_function_change_rate'):
        values = [r[name] for r in rows if r.get(name) is not None]
        out[name] = mean(values) if values else None
    return out


def compare_batches(batches, benchmark):
    trials, seen, policies = [], set(), set()
    for batch in batches:
        plan = read(batch / 'manifest.json')
        if read(batch / 'status.json')['status'] != 'completed':
            raise ValueError(f'Incomplete batch {batch}')
        for m, task, mode, i in product(plan['models'], plan['projects'], plan['pipelines'], range(plan['iters'])):
            key = (m, task, plan['prd'], mode, plan['seeds'][i])
            if key in seen:
                raise ValueError(f'Duplicate pair {key}')
            seen.add(key)
            folder = batch.parent.parent / m / batch.name / f"{task}-{plan['prd']}-{mode}-iter-{i}"
            row = _compare(folder, benchmark, key)
            policies.add((row['kg_policy'], row['budget']))
            trials.append(row)
    if len(policies) != 1:
        raise ValueError('Expected a single KG version and repair budget')
    groups = {k: {v: aggregate([r for r in trials if r[k] == v]) for v in sorted({r[k] for r in trials})}
              for k in KEYS}
    return dict(overall=aggregate(trials), groups=groups, trials=trials)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('batches', nargs='+', type=Path)
    parser.add_argument('--benchmark', type=Path, default=ROOT / 'benchmark')
    parser.add_argument('--csv', type=Path, help='Optional new CSV for paired trials')
    args = parser.parse_args()
    report = compare_batches(args.batches, args.benchmark)
    if args.csv:
        with args.csv.open('x', newline='', encoding='utf-8') as f:
            writer = csv.DictWriter(f, fieldnames=list(dict.fromkeys(k for r in report['trials'] for k in r)))
            writer.writeheader()
            writer.writerows(report['trials'])
    print(json.dumps(report, indent=2, ensure_ascii=False))
