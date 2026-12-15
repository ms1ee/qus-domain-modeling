"""Pair a new Level 3 trial with the FIRST evaluated revision of a Level 2 trial."""
from dataclasses import dataclass
import hashlib
import json
from pathlib import Path
import re

from artifacts import snapshot_hashes, source_digest, read_generated_files
from config import BENCHMARKS
from telemetry import EXEMPT_RESPONSES, POLICY, TERMINAL_RESULTS, usage_totals

INITIAL_FIELDS = ['initial_mode', 'initial_batch', 'initial_source_round', 'initial_source_hash',
                  'initial_baseline_passed', 'initial_recheck_match', 'initial_item_recheck_match',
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

    No baseline model output or repairs are copied into L3 storage or accounting.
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
        raise ValueError(f'Level 2 benchmark hash mismatch: {path}')
    for name, digest in saved['fixed_artifacts'].items():
        file = path / name
        if (name not in ('inputs.json', 'modeling.txt', 'modeling.json') or file.is_symlink()
                or hashlib.sha256(file.read_bytes()).hexdigest() != digest):
            raise ValueError(f'Level 2 fixed input hash mismatch: {file}')
    fixed = _load(path / 'inputs.json')
    provided = {'src/' + name: h for name, h in snapshot_hashes(benchmark / 'src').items()}
    if ('inputs.json' not in saved['fixed_artifacts'] or fixed['provided_files'] != provided
            or fixed['prd'] != (benchmark / f"{identity['prd']}_PRD.md").read_text(encoding='utf-8')
            or fixed['interface'] != BENCHMARKS[task]['interface']
            or bool(fixed['domain_model']) != (identity['pipeline'] == 'modeling')):
        raise ValueError(f'Incompatible Level 2 inputs: {path}')
    # Earlier attempts can be empty or malformed. Do not use final, best or last src/.
    first = next((r for r in state['rounds'] if r['evaluation_executed']), None)
    if (not first or first['round'] != state['initial_round'] or first['budget_round'] != 0
            or first['response_status'] != 'complete' or first['passed'] != state['initial_passed']):
        raise ValueError(f'No verified initial Level 2 evaluation: {path}')
    folder = path / 'rounds' / f"{first['round']:03d}"
    hashes = snapshot_hashes(folder / 'src')
    digest = source_digest(hashes)
    if (folder.is_symlink() or first['source_hash'] != digest or not hashes
            or any(hashes.get(k[4:]) != v for k, v in provided.items())):
        raise ValueError(f'Level 2 initial source hash mismatch: {folder}')
    validation = _load(folder / 'validation.json')
    outcomes = {k: v['status'] == 'pass' for k, v in validation['items'].items()}
    if (any(validation.get(k) != v for k, v in identity.items())
            or validation.get('source_hash') != digest or validation['input_hashes'] != saved['benchmark']
            or validation.get('passed') != first['passed'] or sum(outcomes.values()) != first['passed']
            or {k for k, ok in outcomes.items() if not ok} != set(first['failed_items'])):
        raise ValueError(f'Inconsistent initial Level 2 evaluation: {folder}')
    previous = state['rounds'][:first['round'] + 1]
    provided_hash = source_digest({k[4:]: v for k, v in provided.items()})
    if (not previous or previous[-1] is not first or first['response_retry'] != first['round']
            or any(row['round'] != i or row['budget_round'] or row['response_retry'] != i
                   or row['response_status'] not in EXEMPT_RESPONSES or row['evaluation_executed']
                   or row['source_hash'] != provided_hash or row['changed_paths']
                   for i, row in enumerate(previous[:-1]))):
        raise ValueError(f'Inconsistent Level 2 initial attempts: {path}')
    rejected = tuple(row['response_status'] for row in previous[:-1])
    usages = [r['usage'] or {} for r in previous]
    if 'modeling_seconds' in state:
        usages.append(state.get('modeling_usage') or {})
    totals = usage_totals(usages)
    metadata = {'initial_mode': 'level2', 'initial_batch': path.parent.name,
                'initial_source_round': first['round'], 'initial_source_hash': digest,
                'initial_baseline_passed': first['passed'],
                'reused_llm_seconds': state.get('modeling_seconds', 0) + sum(r['llm_seconds'] for r in previous),
                **{f'reused_{k}': totals[k] for k in ('input_tokens', 'output_tokens', 'reasoning_tokens')}}
    return Initial(folder, metadata, fixed['domain_model'], outcomes, rejected, provided_hash)


def key(model, task, pipeline, seed):
    return f'{model}/{task}/{pipeline}/{seed}'


def resolve(plan, output, benchmark, selection=None):
    """Resolve all pairs before loading a model. Never combine fresh and paired trials."""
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
            if (trial.get('feedback_level') != 2 or trial.get('model') != model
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
