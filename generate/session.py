"""Durable per-trial state; no shared conversation or implicit resume."""
from copy import deepcopy
from datetime import datetime, timezone
from pathlib import Path

from artifacts import write_json
from experiment import DEFAULT_FEEDBACK_LEVEL, TEST_TIMEZONE, effective_max_repairs
from tag_cleanup import POLICY as TAG_CLEANUP_POLICY
from telemetry import POLICY, DEFAULT_RESPONSE_RETRIES, validate_response_retries, EXEMPT_RESPONSES


def now():
    return datetime.now(timezone.utc).isoformat()


def create_state(run_dir: Path, identity: dict, *, max_repairs: int, inputs: dict, settings: dict,
                 max_response_retries=DEFAULT_RESPONSE_RETRIES) -> dict:
    max_repairs = effective_max_repairs(max_repairs, identity.get('feedback_level', DEFAULT_FEEDBACK_LEVEL))
    run_dir = Path(run_dir)
    validate_response_retries(max_response_retries)
    if (run_dir / 'run.json').exists():
        raise FileExistsError(f'Trial already exists; use a new run name: {run_dir}')
    state = {'identity': deepcopy(identity), 'max_repairs': max_repairs, 'repairs_used': 0,
             'test_timezone': TEST_TIMEZONE,
             'tag_cleanup_policy': TAG_CLEANUP_POLICY, 'repair_policy': POLICY,
             'max_response_retries': max_response_retries,
             'status': 'running', 'phase': 'initializing', 'current_round': None,
             'input_hashes': deepcopy(inputs), 'settings': deepcopy(settings), 'rounds': [],
             'initial_round': None, 'best_round': None, 'final_round': None,
             'initial_passed': None, 'best_passed': None, 'final_passed': None,
             'total': None, 'first_pass_round': None, 'started_at': now()}
    write_json(run_dir / 'run.json', state)
    return state


def record_round(run_dir: Path, state: dict, record: dict) -> None:
    number = record['round']
    budget_round = record.get('budget_round', number)
    if number < 0 or not 0 <= budget_round <= state['max_repairs']:
        raise ValueError('Round exceeds the repair budget')
    validation = record.get('validation')
    if validation and validation.get('source_hash') != record.get('source_hash'):
        raise ValueError('Validation does not describe this source revision')
    write_json(Path(run_dir) / 'rounds' / f'{number:03d}' / 'record.json', record)
    score = validation['passed'] if validation else None
    total = validation['total'] if validation else None
    failed = ({key: value['status'] for key, value in validation.get('items', {}).items()
               if value['status'] != 'pass'} if validation else {})
    entry = {key: record.get(key) for key in ('round', 'source_hash', 'changed_paths',
              'response_status', 'request_started_at', 'elapsed_seconds', 'llm_seconds',
              'validation_seconds', 'usage', 'repeat_of_round', 'validation_round', 'tag_cleanup',
              'budget_round', 'counts_as_repair', 'response_retry', 'evaluation_executed',
              'rollback_to_round', 'active_passed', 'active_source_hash', 'active_validation_round')}
    if record.get('reused_initial'):
        entry['reused_initial'] = True
    if 'rejection_occurrence' in record:
        entry['rejection_occurrence'] = record['rejection_occurrence']
        entry['rejected_sha256'] = record['rejected_sha256']
    if 'item_changes' in record:
        entry['item_changes'] = record['item_changes']
    if 'edit_effect' in record:
        entry['edit_effect'] = record['edit_effect']
    if 'kg' in record:
        entry['kg'] = record['kg']
    if 'kg_evaluation' in record:
        entry['kg_evaluation'] = record['kg_evaluation']
    if 'kg_effect' in record:
        entry['kg_effect'] = record['kg_effect']
    entry.update(passed=score, total=total, failed_items=failed)
    entry['failure_counts'] = validation.get('failure_counts', {}) if validation else {}
    state['rounds'] = [r for r in state['rounds'] if r['round'] != number] + [entry]
    requested = record.get('request_started_at') is not None or record.get('response_status') is not None
    charged = requested and record.get('response_status') not in EXEMPT_RESPONSES
    active_round = record.get('active_validation_round', record.get('validation_round', number))
    state.update(current_round=number, last_attempt=number,
                 repairs_used=max(state['repairs_used'], budget_round if charged else 0),
                 final_round=active_round, final_passed=record.get('active_passed', score),
                 active_validation_round=active_round,
                 phase=record.get('phase', 'recorded'), updated_at=now())
    if total is not None:
        state['total'] = total
    if budget_round == 0 and charged and (validation or not state['identity'].get('initial_policy')):
        state.update(initial_round=number, initial_passed=score)
    if score is not None and (state['best_passed'] is None or score > state['best_passed']):
        state.update(best_round=number, best_passed=score)
    if validation and validation.get('all_passed') and state['first_pass_round'] is None:
        state['first_pass_round'] = number
    write_json(Path(run_dir) / 'run.json', state)
