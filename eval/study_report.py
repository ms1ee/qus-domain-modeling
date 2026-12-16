#!/usr/bin/env python3
"""Join matched four-level studies after generation. Never call an LLM or run tests."""
import argparse
from collections import defaultdict
import csv
import hashlib
from itertools import product
from pathlib import Path
import re
from statistics import mean

from provenance_report import ROOT, read, score, targets
from evaluate import managed_result
from experiment import SHARED_POLICY, TEST_TIMEZONE
from artifacts import write_json, snapshot_hashes, source_digest
from telemetry import BLOCKED, TERMINAL_RESULTS, TOKEN_FIELDS, failure_category, failure_counts

KEYS = ('model', 'task', 'prd', 'pipeline', 'seed')
COUNTS = ('blocked', 'unblocked', 'blocked_passed', 'functional_failed', 'functional_repaired',
          'initial_passes', 'lost_passes', 'target_count', 'target_passed', 'target_failed',
          'target_repaired', 'non_target_passes', 'non_target_regressed',
          'deleted_only_count', 'deleted_only_passed', 'retained_count', 'retained_passed',
          'candidate_regressions', 'candidate_repairs', 'rolled_back_regressions', 'equal_score_regressions')
RATES = {'unblocked_rate': ('unblocked', 'blocked'), 'blocked_pass_rate': ('blocked_passed', 'blocked'),
         'functional_repair_rate': ('functional_repaired', 'functional_failed'),
         'regression_rate': ('lost_passes', 'initial_passes'),
         'target_pass_rate': ('target_passed', 'target_count'),
         'target_repair_rate': ('target_repaired', 'target_failed'),
         'non_target_regression_rate': ('non_target_regressed', 'non_target_passes'),
         'deleted_only_pass_rate': ('deleted_only_passed', 'deleted_only_count'),
         'retained_pass_rate': ('retained_passed', 'retained_count')}


def rates(row):
    return {key: row[n] / row[d] if row[d] else None for key, (n, d) in RATES.items()}


def _classify(item):
    if item['status'] == 'pass':
        return 'pass', 'pass'
    category = next(iter(failure_counts({'m': item})))
    if any(failure_category(case) in BLOCKED for case in item['cases']):
        return 'blocked', category
    runnable = item['cases'] and all(c['status'] in ('pass', 'fail') for c in item['cases'])
    return ('functional' if runnable else 'other'), category


def transitions(before, after, gold, deleted, vanilla):
    """One record per scored metric. Regressions are visible even on score ties."""
    if before.keys() != after.keys():
        raise ValueError('Inconsistent metric set')
    rows = []
    for mid, item in before.items():
        old, origin = _classify(item)
        new, reason = _classify(after[mid])
        target = mid in gold or mid in deleted
        kind = ('vanilla' if vanilla else 'mixed' if mid in gold and mid in deleted else
                'modified_only' if mid in gold else 'deleted_only' if mid in deleted else 'non_target')
        ok = new == 'pass'
        rows.append(dict(metric=mid, target_type=kind, initial_category=origin, final_category=reason,
                         initial_status=old, final_status=new, blocked=old == 'blocked',
                         unblocked=old == 'blocked' and new in ('functional', 'pass'),
                         blocked_passed=old == 'blocked' and ok,
                         functional_failed=old == 'functional', functional_repaired=old == 'functional' and ok,
                         initial_passes=old == 'pass', lost_passes=old == 'pass' and not ok,
                         target_count=target, target_passed=target and ok,
                         target_failed=target and old != 'pass',
                         target_repaired=target and old != 'pass' and ok,
                         non_target_passes=kind == 'non_target' and old == 'pass',
                         non_target_regressed=kind == 'non_target' and old == 'pass' and not ok,
                         deleted_only_count=kind == 'deleted_only', deleted_only_passed=kind == 'deleted_only' and ok,
                         retained_count=mid in gold, retained_passed=mid in gold and ok))
    return rows


def candidate_changes(records):
    totals = dict.fromkeys(('candidate_regressions', 'candidate_repairs', 'rolled_back_regressions',
                            'equal_score_regressions'), 0)
    for r in records:
        if not r['evaluation_executed'] or not r['budget_round']:
            continue
        changes = r['item_changes']
        lost, gained = len(changes['regressed']), len(changes['improved'])
        totals['candidate_regressions'] += lost
        totals['candidate_repairs'] += gained
        if r['rollback_to_round'] is not None:
            totals['rolled_back_regressions'] += lost
        if lost == gained:
            totals['equal_score_regressions'] += lost
    return totals


def costs(base, state):
    """Paid counts include rechecks. Equivalent standalone time excludes duplicate rechecks."""
    level = state['identity']['feedback_level']
    repair = [r for r in state['rounds'] if r['budget_round']]
    initial = base['elapsed_seconds']
    recheck = state['rounds'][0]['elapsed_seconds'] if level and state['rounds'] else 0
    row = dict(initial_seconds=initial, recheck_seconds=recheck, actual_seconds=state['elapsed_seconds'],
               repair_seconds=sum(r['elapsed_seconds'] for r in repair),
               initial_modeling_seconds=base.get('modeling_seconds', 0),
               initial_llm_seconds=base['llm_seconds'], actual_llm_seconds=state['llm_seconds'],
               actual_validation_seconds=state['validation_seconds'])
    row['equivalent_seconds'] = initial + row['repair_seconds']
    for field in (*TOKEN_FIELDS, *(k + '_known' for k in TOKEN_FIELDS),
                  *(k + '_missing_requests' for k in TOKEN_FIELDS),
                  'token_usage_missing_requests', 'model_request_count', 'response_rejection_count',
                  'response_retry_count', 'code_change_count', 'evaluation_count', 'rollback_count'):
        a, paid = base[field], state[field]
        row['actual_' + field] = paid
        if field.startswith(('input_', 'output_', 'reasoning_')):
            row['initial_' + field] = a
            row['repair_' + field] = paid if level else 0
        if field == 'evaluation_count' and recheck:
            paid -= 1
        row['equivalent_' + field] = (a if not level else None if a is None or paid is None else a + paid)
    return row


def _check_initial(folder, state, baseline, original, inputs):
    identity = state['identity']
    if (state['status'] not in TERMINAL_RESULTS or state['test_timezone'] != TEST_TIMEZONE
            or any(state['settings'].get(k) != original['settings'].get(k)
                   for k in ('sampling', 'api', 'output_contract'))
            or identity['initial_policy'] != original['identity']['initial_policy']
            or read(folder / 'inputs.json') != inputs
            or state['initial_passed'] != original['initial_passed'] or state['total'] != original['total']):
        raise ValueError(f'Incompatible result: {folder}')
    if identity['feedback_level']:
        if (state['initial_batch'] != baseline.parent.name
                or state['initial_state_hash'] != hashlib.sha256((baseline / 'run.json').read_bytes()).hexdigest()
                or state['initial_source_round'] != original['initial_round']
                or state['initial_source_hash'] != (original['source_hash'] if original['initial_round'] is not None else None)):
            raise ValueError(f'Wrong common source: {folder}')
        if original['initial_round'] is None:
            if state['status'] != 'unscored_initial' or state['rounds'] or state['model_request_count']:
                raise ValueError(f'Unscored baseline was regenerated: {folder}')
        elif not (state['initial_item_recheck_match'] and state['initial_recheck_match']
                  and state['initial_round'] == 0 and state['rounds'][0]['reused_initial']):
            raise ValueError(f'Initial recheck mismatch: {folder}')
    if state['initial_round'] is not None:
        path = folder / 'rounds' / f"{state['initial_round']:03d}"
        validation = read(path / 'validation.json')
        if (source_digest(snapshot_hashes(path / 'src')) != original['source_hash']
                or validation['source_hash'] != original['source_hash']
                or validation['input_hashes'] != original['input_hashes']['benchmark']
                or validation['test_timezone'] != TEST_TIMEZONE):
            raise ValueError(f'Inconsistent snapshot: {path}')
        return {m: item['status'] == 'pass' for m, item in validation['items'].items()}


def _trial(folder, stage, key):
    state = read(folder / 'run.json')
    identity = state['identity']
    if (tuple(identity[k] for k in KEYS) != key or identity['iter'] != 0
            or identity['feedback_level'] != stage['feedback_level'] or state['max_repairs'] != stage['max_repairs']
            or state['max_response_retries'] != stage['max_response_retries']
            or identity['initial_policy'] != stage['initial_policy']
            or identity.get('kg_policy') != stage.get('kg_policy')
            or identity.get('diagnostic_policy') != stage.get('diagnostic_policy')):
        raise ValueError(f'Unexpected settings: {folder}')
    result = managed_result(folder)
    if result['status'] != state['status']:
        raise ValueError(f'Failed integrity check: {folder}')
    return state, result


def _first_prompt_match(paths):
    texts = []
    for level in (2, 3):
        path = paths[level][0] / 'rounds/001/prompt.txt'
        if not path.exists():
            return None
        text = path.read_text(encoding='utf-8')
        texts.append(re.sub(r'\n\n<Provenance>\n.*?\n</Provenance>(?=\n\n<RepairHistory>)', '', text,
                            count=1, flags=re.S))
    return texts[0] == texts[1]


def _group_stages(plan, output, stages):
    # Older studies can still be reported, but versions cannot mix within one study.
    if plan['initial_policy'] not in ('neutral-initial-v1', SHARED_POLICY):
        raise ValueError('Unknown initial generation policy')
    groups = defaultdict(dict)
    for stage in stages:
        name = stage['run_name']
        level = stage['feedback_level']
        batch = output / 'batches' / name
        manifest = read(batch / 'manifest.json')
        if (read(batch / 'status.json')['status'] != 'completed'
                or any(manifest[k] != v for k, v in stage.items())
                or stage['max_repairs'] != (5 if level else 0) or stage['max_response_retries'] != 3
                or stage['seeds'] != [42] or stage['seed_base'] != 42 or stage['iters'] != 1
                or stage['test_timezone'] != TEST_TIMEZONE or stage['initial_policy'] != plan['initial_policy']
                or (level and stage.get('diagnostic_policy') != plan.get('diagnostic_policy'))
                or (level == 3 and stage['kg_policy'] != plan['kg_policy'])):
            raise ValueError(f'Incomplete or inconsistent batch: {name}')
        for model, task, mode in product(stage['models'], stage['projects'], stage['pipelines']):
            key = (model, task, stage['prd'], mode, stage['seed_base'])
            if level in groups[key]:
                raise ValueError(f'Duplicate level for {key}')
            folder = output / model / name / f"{task}-{stage['prd']}-{mode}-iter-0"
            groups[key][level] = folder, stage
    return groups


def validate_baselines(plan, output):
    """Check reused results without running tests or reading offline defect labels."""
    names = set(plan['reused_batches'])
    stages = [stage for stage in plan['stages'] if stage['run_name'] in names]
    for key, paths in _group_stages(plan, output, stages).items():
        if 0 not in paths or 3 in paths:
            raise ValueError(f'Invalid control levels for {key}')
        baseline = paths[0][0]
        base, first = _trial(*paths[0], key)
        inputs = read(baseline / 'inputs.json')
        expected = {m: v['status'] == 'pass' for m, v in first['items'].items()} or None
        for level, (folder, stage) in paths.items():
            state = _trial(folder, stage, key)[0] if level else base
            if _check_initial(folder, state, baseline, base, inputs) != expected:
                raise ValueError(f'Initial metric mismatch: {folder}')


def _groups(plan, output):
    groups = _group_stages(plan, output, plan['stages'])
    if len(groups) != plan['initials'] or len(groups) * 4 != plan['trials']:
        raise ValueError('Study dimensions differ from schedule')
    return groups


def summarize(rows):
    totals = {k: sum(row[k] for row in rows) for k in COUNTS}
    measured = [row['pass_rate'] for row in rows if row['pass_rate'] is not None]
    counts = {k: sum(row[k] for row in rows) if all(row[k] is not None for row in rows) else None
              for k in rows[0] if k.startswith(('actual_', 'equivalent_'))
              or k in ('repair_seconds', 'recheck_seconds', 'repairs_used')}
    summary = dict(trials=len(rows), scored=len(measured), unscored=len(rows)-len(measured),
                   unscored_rate=(len(rows) - len(measured)) / len(rows),
                   mean_pass_rate_zero_filled=sum(measured) / len(rows),
                   mean_pass_rate=mean(measured) if measured else None, **totals, **rates(totals), **counts)
    if rows[0]['feedback_level'] == 3:
        for name in ('hit@1', 'hit@3', 'hit@5', 'linked_hit@3', 'mrr', 'kg_feedback_rate'):
            values = [r[name] for r in rows if r.get(name) is not None]
            summary['mean_' + name] = mean(values) if values else None
        summary['ranked_trials'] = sum(r['ranked'] > 0 for r in rows)
        for name in ('deleted_only', 'deleted_alerts', 'deleted_section_matches',
                     'non_deleted_observations', 'non_deleted_alerts'):
            summary[name] = sum(r[name] for r in rows)
        for name in ('deleted_alerts', 'deleted_section_matches', 'non_deleted_alerts'):
            denom = summary['non_deleted_observations' if name.startswith('non_') else 'deleted_only']
            summary[name + '_rate'] = summary[name] / denom if denom else None
    return summary


def report(directory, benchmark, *, project=None):
    plan = read(directory / 'study.json')
    if project is not None:
        stages = [s for s in plan['stages'] if s['projects'] == [project]]
        if not stages or not plan.get('project_first'):
            raise ValueError(f'No independent project schedule for {project}')
        count = sum(len(s['models']) * len(s['pipelines']) for s in stages if s['feedback_level'] == 0)
        plan = {**plan, 'stages': stages, 'initials': count, 'trials': 4 * count}
    rows, items, pairs = [], [], []
    for key, paths in _groups(plan, directory.parent.parent).items():
        if set(paths) != set(range(4)):
            raise ValueError(f'Missing level for {key}')
        baseline = paths[0][0]
        base, first = _trial(*paths[0], key)
        inputs = read(baseline / 'inputs.json')
        expected = {m: v['status'] == 'pass' for m, v in first['items'].items()} or None
        gold, deleted = targets(benchmark, baseline, base['identity'])
        pair = dict(zip(KEYS, key))
        reached = {}
        for level in range(4):
            folder, stage = paths[level]
            state, final = _trial(folder, stage, key) if level else (base, first)
            if _check_initial(folder, state, baseline, base, inputs) != expected:
                raise ValueError(f'Initial metric mismatch: {folder}')
            ident = state['identity']
            changes = transitions(first['items'], final['items'], gold, deleted, ident['prd'] == 'vanilla')
            items.extend({**ident, **change} for change in changes)
            counts = {k: sum(int(row.get(k, False)) for row in changes) for k in COUNTS}
            counts.update(candidate_changes(state['rounds']))
            rate = final['passed']/state['total'] if final['passed'] is not None else None
            pair[f'l{level}_rate'] = rate
            pair[f'l{level}_passed'] = final['passed']
            reached[level] = {m for m, v in final['items'].items() if v['status'] == 'pass'}
            row = {**ident, 'batch': stage['run_name'], 'status': state['status'],
                   'common_source': base['source_hash'] if expected else None,
                   'initial_passed': base['initial_passed'], 'final_passed': final['passed'],
                   'total': state['total'], 'pass_rate': rate, 'repairs_used': state['repairs_used'],
                   **counts, **rates(counts), **costs(base, state)}
            if level == 3:
                row.update(score(folder, benchmark))
                row.update({k: v for k, v in state.items() if k.startswith('kg_')})
            rows.append(row)
        pair.update(total=base['total'], first_repair_context_match=_first_prompt_match(paths),
                    only_l3_pass=' '.join(sorted(reached[3] - reached[2])),
                    only_l2_pass=' '.join(sorted(reached[2] - reached[3])),
                    l3_minus_l2_pp=100*(pair['l3_rate']-pair['l2_rate']) if expected else None)
        pairs.append(pair)
    summary = [{'feedback_level': level, **summarize([r for r in rows if r['feedback_level'] == level])}
               for level in range(4)]
    differences = [r['l3_minus_l2_pp'] for r in pairs if r['l3_minus_l2_pp'] is not None]
    paired = {'scored_pairs': len(differences), 'unscored_pairs': len(pairs)-len(differences),
              'better': sum(d > 0 for d in differences), 'equal': sum(d == 0 for d in differences),
              'worse': sum(d < 0 for d in differences),
              'l3_minus_l2_pp': mean(differences) if differences else None,
              'first_repair_context_mismatches': sum(r['first_repair_context_match'] is False for r in pairs)}
    return dict(study=plan['study'], summary=summary, trials=rows, items=items, comparison=pairs,
                paired=paired)


def write_report(directory, benchmark=ROOT / 'benchmark', *, project=None):
    result = report(directory, benchmark, project=project)
    if project is not None:
        directory = directory / 'projects' / project
        directory.mkdir(parents=True, exist_ok=True)
    for key in ('summary', 'trials', 'items', 'comparison'):
        rows = result[key]
        fields = list(dict.fromkeys(k for row in rows for k in row)) or [*KEYS, 'feedback_level', 'metric']
        path = directory / (key + '.csv')
        with path.open('w', newline='', encoding='utf-8') as stream:
            writer = csv.DictWriter(stream, fieldnames=fields)
            writer.writeheader()
            writer.writerows(rows)
    write_json(directory / 'report.json', result)
    print(f"Report saved at {directory} ({len(result['trials'])} trials)")


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('directory', type=Path, help='output/studies/<name>')
    parser.add_argument('--project', help='Rebuild a completed project in a project-first study')
    args = parser.parse_args()
    write_report(args.directory.resolve(), project=args.project)
