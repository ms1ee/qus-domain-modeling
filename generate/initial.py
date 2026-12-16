"""Validate and import a neutral Level 0 source or a legacy Level 2 initial revision."""
from dataclasses import dataclass
import hashlib
import json
from pathlib import Path
import re

from artifacts import snapshot_hashes, source_digest, read_generated_files
from config import BENCHMARKS
from experiment import SHARED_POLICY, TEST_TIMEZONE
from telemetry import EXEMPT_RESPONSES, POLICY, TERMINAL_RESULTS, usage_totals

INITIAL_FIELDS = ['initial_policy', 'initial_mode', 'initial_state_hash', 'initial_batch', 'initial_source_round', 'initial_source_hash',
                  'initial_baseline_passed', 'initial_recheck_match', 'initial_item_recheck_match',
                  'initial_recheck_differences',
                  'reused_llm_seconds',
                  'reused_input_tokens', 'reused_output_tokens', 'reused_reasoning_tokens']


def _load(path):
    return json.loads(path.read_text(encoding='utf-8'))


@dataclass
class Initial:
    path: Path
    metadata: dict
    domain: str
    outcomes: dict
    rejected: tuple
    provided_hash: str

    def changes(self, protected):
        if source_digest(snapshot_hashes(self.path / 'src')) != self.metadata['initial_source_hash']:
            raise ValueError('Initial source hash changed after selection')
        return {'updates': read_generated_files(self.path, protected), 'deletes': []}


def replay_history(rejected, provided_hash, records):
    """Project only pre-evaluation rejections into the prompt's numbering space.

    Baseline responses and repairs stay out of a new arm's storage and accounting.
    """
    offset = len(rejected)
    if not offset:
        return records
    history = [dict(round=i, budget_round=0, counts_as_repair=False, response_retry=i,
                    response_status=status, changed_paths=[], source_hash=provided_hash,
                    repeat_of_round=i-1 if i else None)
               for i, status in enumerate(rejected)]
    for record in records:
        row = record.copy()
        if row['round'] == 0:
            row['response_retry'] = offset
        for field in ('round', 'repeat_of_round', 'validation_round', 'rollback_to_round',
                      'active_validation_round'):
            if row.get(field) is not None:
                row[field] += offset
        history.append(row)
    return history


def _validate(path, state, benchmark):
    identity = state['identity']
    task = identity['task']
    saved = state['input_hashes']
    if snapshot_hashes(benchmark) != saved['benchmark']:
        raise ValueError(f'baseline benchmark hash mismatch: {path}')
    for name, digest in saved['fixed_artifacts'].items():
        file = path / name
        if (name not in ('inputs.json', 'modeling.txt', 'modeling.json') or file.is_symlink()
                or hashlib.sha256(file.read_bytes()).hexdigest() != digest):
            raise ValueError(f'baseline fixed input hash mismatch: {file}')
    fixed = _load(path / 'inputs.json')
    provided = {'src/' + name: h for name, h in snapshot_hashes(benchmark / 'src').items()}
    if ('inputs.json' not in saved['fixed_artifacts'] or fixed['provided_files'] != provided
            or fixed['prd'] != (benchmark / f"{identity['prd']}_PRD.md").read_text(encoding='utf-8')
            or fixed['interface'] != BENCHMARKS[task]['interface']
            or fixed.get('allowed_packages', []) != BENCHMARKS[task].get('packages', [])
            or bool(fixed['domain_model']) != (identity['pipeline'] == 'modeling')):
        raise ValueError(f'Incompatible baseline inputs: {path}')
    shared = identity.get('feedback_level') == 0
    provided_hash = source_digest({k[4:]: v for k, v in provided.items()})
    if shared:
        if (identity.get('initial_policy') != SHARED_POLICY or state['max_repairs'] != 0
                or state['test_timezone'] != TEST_TIMEZONE or state['repairs_used']
                or any(r['budget_round'] for r in state['rounds'])):
            raise ValueError(f'Incompatible shared baseline: {path}')
        if state['initial_round'] is None:
            attempts = state['rounds']
            size = len(attempts)
            limit = state['max_response_retries'] + 1
            last = attempts[-1]['response_status'] if attempts else None
            exhausted = (state['status'] == 'response_retry_limit' and size == limit
                         and last in EXEMPT_RESPONSES)
            rejected = (state['status'] == 'repair_limit'
                        and last in ('incomplete', 'unsupported_tool_call', 'protocol_error'))
            if (not (exhausted or rejected) or size > limit or state['final_passed'] is not None
                    or state['initial_passed'] is not None or state['source_hash'] != provided_hash
                    or any(r['response_status'] not in EXEMPT_RESPONSES for r in attempts[:-1])
                    or any(r['evaluation_executed'] or r['source_hash'] != provided_hash
                           or r['response_retry'] != i or r['round'] != i or r['changed_paths']
                           for i, r in enumerate(attempts))):
                raise ValueError(f'Invalid unscored initial: {path}')
            meta = {'initial_mode': 'shared_l0', 'initial_batch': path.parent.name,
                    'initial_source_round': None, 'initial_source_hash': None}
            return Initial(path, meta, fixed['domain_model'], {}, (), provided_hash)
    # Earlier attempts can be empty or malformed. Do not use final, best or last src/.
    first = next((r for r in state['rounds'] if r['evaluation_executed']), None)
    if (not first or first['round'] != state['initial_round'] or first['budget_round'] != 0
            or first['response_status'] != 'complete' or first['passed'] != state['initial_passed']):
        raise ValueError(f'No verified initial baseline evaluation: {path}')
    folder = path / 'rounds' / f"{first['round']:03d}"
    hashes = snapshot_hashes(folder / 'src')
    digest = source_digest(hashes)
    if (folder.is_symlink() or first['source_hash'] != digest or not hashes
            or any(hashes.get(k[4:]) != v for k, v in provided.items())):
        raise ValueError(f'baseline initial source hash mismatch: {folder}')
    validation = _load(folder / 'validation.json')
    outcomes = {k: v['status'] == 'pass' for k, v in validation['items'].items()}
    if (any(validation.get(k) != v for k, v in identity.items())
            or validation.get('source_hash') != digest or validation['input_hashes'] != saved['benchmark']
            or validation.get('passed') != first['passed'] or sum(outcomes.values()) != first['passed']
            or {k for k, ok in outcomes.items() if not ok} != set(first['failed_items'])):
        raise ValueError(f'Inconsistent initial baseline evaluation: {folder}')
    previous = state['rounds'][:first['round'] + 1]
    if shared and (len(previous) != len(state['rounds']) or len(previous) > state['max_response_retries'] + 1
                   or state['source_hash'] != digest or source_digest(snapshot_hashes(path / 'src')) != digest
                   or state['final_passed'] != first['passed'] or validation.get('test_timezone') != TEST_TIMEZONE):
        raise ValueError(f'Inconsistent shared baseline: {path}')
    if (not previous or previous[-1] is not first or first['response_retry'] != first['round']
            or any(row['round'] != i or row['budget_round'] or row['response_retry'] != i
                   or row['response_status'] not in EXEMPT_RESPONSES or row['evaluation_executed']
                   or row['source_hash'] != provided_hash or row['changed_paths']
                   for i, row in enumerate(previous[:-1]))):
        raise ValueError(f'Inconsistent baseline initial attempts: {path}')
    rejected = tuple(row['response_status'] for row in previous[:-1])
    usages = [r['usage'] or {} for r in previous]
    if 'modeling_seconds' in state:
        usages.append(state.get('modeling_usage') or {})
    totals = usage_totals(usages)
    metadata = {'initial_mode': 'shared_l0' if shared else 'level2', 'initial_batch': path.parent.name,
                'initial_source_round': first['round'], 'initial_source_hash': digest,
                'initial_baseline_passed': first['passed'],
                'reused_llm_seconds': state.get('modeling_seconds', 0) + sum(r['llm_seconds'] for r in previous),
                **{f'reused_{k}': totals[k] for k in ('input_tokens', 'output_tokens', 'reasoning_tokens')}}
    return Initial(folder, metadata, fixed['domain_model'], outcomes, rejected, provided_hash)


def key(model, task, pipeline, seed):
    return f'{model}/{task}/{pipeline}/{seed}'


def resolve(plan, output, benchmark, selection=None):
    """Resolve all pairs before loading a model. Never combine fresh and paired trials."""
    if plan.get('shared_initial'):
        return resolve_shared(plan, Path(output), Path(benchmark))
    if plan['feedback_level'] != 3:
        if selection is not None:
            raise ValueError('--initial-from requires --feedback-level 3')
        return {}
    if selection == 'fresh':
        return {}
    names = None if selection in (None, 'auto') else selection.split(',')
    if names and any(not re.fullmatch(r'[A-Za-z0-9_][A-Za-z0-9_.-]{0,139}', n) for n in names):
        raise ValueError('--initial-from expects batch names only')
    wanted = {key(m, t, p, seed): [] for m in plan['models'] for t in plan['projects']
              for p in plan['pipelines'] for seed in plan['seeds']}
    found = False
    for model in plan['models']:
        base = Path(output) / model
        for f in sorted(base.glob(f"*/[0-9]*-{plan['prd']}-*-iter-*/run.json")):
            if names and f.parent.parent.name not in names:
                continue
            state = _load(f)
            trial = state.get('identity', {})
            if (trial.get('feedback_level') != 2 or trial.get('initial_policy')
                    or trial.get('model') != model
                    or trial.get('prd') != plan['prd'] or state.get('repair_policy') != POLICY):
                continue
            found = True
            k = key(model, trial['task'], trial['pipeline'], trial['seed'])
            if k in wanted and state['status'] in TERMINAL_RESULTS and state['initial_round'] is not None:
                wanted[k].append((f.parent, state))
    if not found and selection is None:
        return {}  # New workspace with no baseline. Explicit 'auto' always requires one.
    selected = {}
    for k, matches in wanted.items():
        if len(matches) != 1:
            raise ValueError(f'Expected one completed Level 2 source for {k}, found {len(matches)}. '
                             'Select --initial-from BATCH[,BATCH...] or fresh.')
        path, state = matches[0]
        selected[k] = _validate(path, state, Path(benchmark) / state['identity']['task'])
    return selected


def resolve_shared(plan, output, benchmark):
    # Exact source only. No search over past studies and no fallback to a fresh draw.
    batch = plan['shared_initial']
    if (plan['feedback_level'] not in (1, 2, 3) or plan.get('initial_from')
            or not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.-]{0,139}', batch)
            or len(plan['seeds']) != 1):
        raise ValueError('Expected one neutral Level 0 batch for this study')
    pairs = {}
    for model in plan['models']:
        for task in plan['projects']:
            for pipeline in plan['pipelines']:
                seed = plan['seeds'][0]
                path = output / model / batch / f"{task}-{plan['prd']}-{pipeline}-iter-0"
                data = (path / 'run.json').read_bytes()
                state = json.loads(data)
                identity = {'model': model, 'task': task, 'prd': plan['prd'], 'pipeline': pipeline,
                            'iter': 0, 'seed': seed, 'feedback_level': 0, 'initial_policy': SHARED_POLICY}
                if (any(state['identity'].get(k) != v for k, v in identity.items())
                        or state['status'] not in TERMINAL_RESULTS or state['repair_policy'] != POLICY
                        or state['max_response_retries'] != plan['max_response_retries']):
                    raise ValueError(f'Wrong or incomplete shared initial: {path}')
                pair = _validate(path, state, benchmark / task)
                pair.metadata['initial_state_hash'] = hashlib.sha256(data).hexdigest()
                pairs[key(model, task, pipeline, seed)] = pair
    return pairs
