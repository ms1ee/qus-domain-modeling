"""Finite, observable code repair using current artifacts rather than chat history."""
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import shutil
import sys
import time
from collections import Counter

from llm import request_completion
from artifacts import (ArtifactIntegrityError, ResponseFormatError, parse_changes,
                       publish_revision, read_generated_files, snapshot_hashes,
                       source_digest, write_json, restore_revision)
from initial import INITIAL_FIELDS, replay_history
from context import ContextBudgetError, build_prompt, fit_prompt
from diagnostics import Edits, code_issues, edit_text, issue_text
from session import create_state, now, record_round
from tag_cleanup import normalize_response, cleanup_report, has_python_markup, has_unclaimed_fence
from experiment import DEFAULT_FEEDBACK_LEVEL, SHARED_POLICY, validate_feedback_level, effective_max_repairs
from provenance.loadability import public_module_paths
from telemetry import (COUNTER_FIELDS, USAGE_FIELDS, kg_totals, kg_evaluation, DEFAULT_RESPONSE_RETRIES, EXEMPT_RESPONSES,
                       validate_response_retries, usage_totals, execution_counts)

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'eval'))
import evaluate as evaluation


def response_complete(text, usage):
    return bool(text.strip()) and usage.get('response_complete', usage.get('stop_reason') in
                                            (None, 'stop', 'end_turn', 'stop_sequence'))


def validate_study_submission(text, changes, fixed, *, initial):
    """Check the public submission contract only, before publishing any files."""
    if has_unclaimed_fence(text):
        raise ResponseFormatError('Do not mix Markdown source blocks and file tags.')
    updates = changes['updates']
    errors = []
    if initial:
        paths = set(updates) | set(fixed.get('provided_files', {}))
        missing = [stem + '.py' for stem in public_module_paths(fixed['interface'])
                   if stem + '.py' not in paths and stem + '/__init__.py' not in paths]
        if missing:
            errors.append('Missing public interface modules: ' + ', '.join(missing) + '.')
    markup = [path for path, body in updates.items() if path.endswith('.py') and has_python_markup(body)]
    if markup:
        errors.append('HTML/XML markup inside Python: ' + ', '.join(markup) +
                      '. Use plain Python, # comments or an empty package initializer.')
    if errors:
        raise ResponseFormatError(' '.join(errors))


def retry_feedback(record, limit):
    """Explain rejection without exposing evaluation data or changing the seed."""
    retry = record['response_retry'] + 1
    reason = ('The final answer was empty. Put the files in your final answer.'
              if record['response_status'] == 'empty_response' else record['format_error'])
    repeat = record['rejection_occurrence']
    parts = [f'Response retry {retry}/{limit}. No files from the rejected response were applied.', reason]
    if repeat > 1:
        parts.append(f'The identical response was rejected {repeat} times in this step. '
                     'Change the submission to address the reported issue before sending it again.')
    parts.append('Resubmit the entire project including every public module in one answer.'
                 if record['budget_round'] == 0 else 'Resubmit only changed or new files with full contents.')
    parts.append('Use <file path="src/path/to/file.py">complete contents</file> per file. '
                 'Use real paths. Do not use Markdown, explanations or diffs.')
    return ' '.join(parts)


def finish_trial(run_dir, state, status, validation=None, error=None):
    """Persist a terminal outcome even when there is no measurable test score."""
    run_dir = Path(run_dir)
    try:
        hashes = snapshot_hashes(run_dir / 'src')
        digest = source_digest(hashes)
    except (OSError, ArtifactIntegrityError):
        hashes, digest = {}, None
    if status == 'integrity_error' or not validation or validation.get('source_hash') != digest:
        validation = None
    state.update(status=status, phase='finished', finished_at=now(), source_hash=digest,
                 final_passed=validation['passed'] if validation else None)
    if validation:
        state['total'] = validation['total']
    if error is not None:
        state['error'] = str(error) or type(error).__name__
    entries = state['rounds']
    usages = [r.get('usage') or {} for r in entries if r.get('request_started_at') is not None
              or r.get('usage') is not None]
    if 'modeling_seconds' in state:
        usages.insert(0, state.get('modeling_usage') or {})
    state.update(usage_totals(usages))
    state.update(execution_counts(entries, 'modeling_seconds' in state))
    kg = kg_totals(entries) if state['identity'].get('feedback_level') == 3 else {}
    state.update(kg)
    state['failure_counts'] = validation.get('failure_counts', {}) if validation else None
    failures = Counter()
    for entry in entries:
        if entry.get('evaluation_executed'):
            failures.update(entry.get('failure_counts', {}))
    state['evaluation_failure_counts'] = dict(failures)
    state['llm_seconds'] = state.get('modeling_seconds', 0) + sum(r.get('llm_seconds') or 0 for r in entries)
    state['validation_seconds'] = sum(r.get('validation_seconds') or 0 for r in entries)
    state['elapsed_seconds'] = (datetime.now(timezone.utc) - datetime.fromisoformat(state['started_at'])).total_seconds()
    usage = {'codegen': next((r.get('usage') or {} for r in entries if r['round'] == 0), {}),
             'repairs': [r.get('usage') for r in entries if r['round'] > 0],
             'files': ['src/' + name for name in hashes], 'status': status,
             'totals': {key: state[key] for key in ('input_tokens', 'output_tokens', 'reasoning_tokens',
                                                   'cache_read_tokens', 'http_attempts', 'retries',
                                                   'llm_seconds', 'validation_seconds', *USAGE_FIELDS, *COUNTER_FIELDS)}}
    usage['totals'].update(kg)
    paired_fields = {k: state[k] for k in INITIAL_FIELDS if k in state}
    if paired_fields:
        usage['shared_initial' if state['identity'].get('initial_policy') else 'level2_initial'] = paired_fields
    if state.get('modeling_usage') is not None:
        usage['modeling'] = state['modeling_usage']
    write_json(run_dir / 'usage.json', usage)
    result_path = run_dir / 'result.json'
    if validation:
        result = {**validation, **kg, **paired_fields, **{key: state[key] for key in ('status', 'repairs_used', 'first_pass_round',
                  'initial_passed', 'best_passed', 'final_passed', 'initial_round', 'best_round', 'final_round',
                  'llm_seconds', 'validation_seconds', 'input_tokens', 'output_tokens', 'reasoning_tokens',
                  'http_attempts', 'retries', *USAGE_FIELDS, *COUNTER_FIELDS,
                  'repair_policy', 'max_response_retries', 'last_attempt', 'evaluation_failure_counts')}}
        write_json(result_path, result)
    else:
        result_path.unlink(missing_ok=True)
    write_json(run_dir / 'run.json', state)
    print(f'  [Trial] {status}; repairs={state["repairs_used"]}/{state["max_repairs"]}; '
          f'final={state["final_passed"]}/{state["total"]}', flush=True)
    return state


def run_trial(llm, *, identity: dict, fixed: dict, run_dir: Path, max_repairs: int = 10,
              state: dict | None = None, max_response_retries=DEFAULT_RESPONSE_RETRIES, paired=None) -> dict:
    feedback_level = validate_feedback_level(identity.get('feedback_level', DEFAULT_FEEDBACK_LEVEL))
    max_repairs = effective_max_repairs(max_repairs, feedback_level)
    validate_response_retries(max_response_retries)
    run_dir = Path(run_dir)
    benchmark = Path(evaluation.BENCHMARK_DIR) / identity['task']
    state = state if state is not None else create_state(
        run_dir, identity, max_repairs=max_repairs, inputs={'benchmark': snapshot_hashes(benchmark)},
        settings=getattr(llm, 'settings', {}), max_response_retries=max_response_retries)
    protected = set(fixed.get('provided_files', {}))
    validation, validation_round, feedback = None, None, None
    kg_cache = {}
    edits = Edits() if feedback_level in (1, 2, 3) else None
    issues = {}
    offset = len(paired.rejected) if paired else 0
    expected_source = {}
    expected_inputs = state['input_hashes']['benchmark']
    record = None
    phase = 'initializing'
    frozen = {}
    best_validation, best_round = None, None
    budget_round, response_retry = 0, 0
    study = identity.get('initial_policy') == SHARED_POLICY
    rejected = Counter()

    def guard():
        if snapshot_hashes(benchmark) != expected_inputs or snapshot_hashes(run_dir / 'src') != expected_source:
            raise ArtifactIntegrityError('Benchmark input or current source changed outside the revision publisher')
        for name, digest in frozen.items():
            path = run_dir / name
            if path.is_symlink() or not path.is_file() or hashlib.sha256(path.read_bytes()).hexdigest() != digest:
                raise ArtifactIntegrityError(f'Fixed input changed: {name}')
        for path, digest in fixed.get('provided_files', {}).items():
            if expected_source.get(path.removeprefix('src/')) != digest:
                raise ArtifactIntegrityError(f'Provided data changed: {path}')

    try:
        expected_source = snapshot_hashes(run_dir / 'src')
        state['total'] = len(evaluation.unit_test_items(identity['task']))
        fixed_view = {key: fixed.get(key) for key in ('prd', 'interface', 'domain_model', 'provided_files')}
        if fixed.get('allowed_packages'):
            fixed_view['allowed_packages'] = fixed['allowed_packages']
        write_json(run_dir / 'inputs.json', fixed_view)
        frozen = {name: hashlib.sha256((run_dir / name).read_bytes()).hexdigest()
                  for name in ('inputs.json', 'modeling.txt', 'modeling.json') if (run_dir / name).exists()}
        state['input_hashes']['fixed_artifacts'] = frozen
        write_json(run_dir / 'run.json', state)
        if paired and paired.metadata.get('initial_mode') == 'shared_l0' and not paired.outcomes:
            return finish_trial(run_dir, state, 'unscored_initial', error='No evaluated Level 0 revision')
        for number in range((max_repairs + 1) * (max_response_retries + 1)):
            started = time.monotonic()
            directory = run_dir / 'rounds' / f'{number:03d}'
            directory.mkdir(parents=True)
            record = {'round': number, 'budget_round': budget_round, 'response_retry': response_retry,
                      'counts_as_repair': False, 'evaluation_executed': False,
                      'phase': 'preparing_input', 'request_started_at': None,
                      'response_status': None, 'changed_paths': [], 'usage': None,
                      'source_hash': source_digest(expected_source), 'validation': validation,
                      'validation_round': validation_round, 'llm_seconds': 0, 'validation_seconds': 0}
            phase = 'preparing_input'
            state.update(phase=phase, current_round=number)
            write_json(run_dir / 'run.json', state)
            guard()
            if paired and number == 0:
                # Only source bytes enter the trial. Regrade in the current isolated
                # evaluator before any KG construction, even when max_repairs is zero.
                phase = 'loading_initial'
                revision = publish_revision(run_dir, directory, paired.changes(protected), protected)
                if revision['source_hash'] != paired.metadata['initial_source_hash']:
                    raise ArtifactIntegrityError('Published code differs from the initial snapshot')
                expected_source = revision['source_hashes']
                record.update(revision, response_status='complete', reused_initial=True)
                print(f"  [Initial] imported {state['initial_batch']} round {state['initial_source_round']}", flush=True)
            else:
                files = read_generated_files(run_dir, protected)
                history = state['rounds']
                if paired:
                    history = replay_history(paired.rejected, paired.provided_hash, history)
                request_fixed = {**fixed, 'round': number + offset, 'max_repairs': max_repairs,
                                 'budget_round': budget_round, 'response_retry': response_retry}
                kg_views = {}
                if edits is not None and validation is not None:
                    if validation['source_hash'] != record['source_hash']:
                        raise ArtifactIntegrityError('Feedback validation does not match active source')
                    if validation_round not in issues:
                        issues[validation_round] = code_issues(run_dir / 'src', fixed, validation)
                    record['code_issues'] = issues[validation_round]
                    notes = (issue_text(record['code_issues'], feedback_level),
                             edit_text(state['rounds'], feedback_level, offset))
                    request_fixed['code_diagnostics'] = '\n'.join(filter(None, notes))
                if feedback_level == 3 and validation is not None:
                    phase = 'building_kg'
                    from provenance.retrieval import exposure, request_evidence
                    evidence, kg_views, record['kg'] = request_evidence(
                        kg_cache, run_dir, benchmark, fixed, validation, validation_round)
                    write_json(directory / 'kg.json', evidence)
                    guard()
                    phase = 'preparing_input'
                if hasattr(llm, 'runtime'):
                    packed = fit_prompt(request_fixed, files, validation, history,
                                        preflight=llm.runtime.preflight, format_error=feedback,
                                        feedback_level=feedback_level, kg_views=kg_views)
                else:
                    packed = {'prompt': build_prompt(request_fixed, files, validation, history,
                                                    format_error=feedback, feedback_level=feedback_level,
                                                    kg_text=next(iter(kg_views.values()), None)),
                              'rendered_tokens': None, 'input_budget': None, 'omissions': [],
                              'feedback_level': feedback_level,
                              'history_mode': 'none' if feedback_level == 0 else 'full', 'error_chars': 6000}
                if paired:
                    packed.update(prompt_round=number + offset, restored_initial_attempts=offset)
                if 'kg' in record:
                    limit = packed.setdefault('kg_limit', max(kg_views, default=0))
                    kg = record['kg']
                    kg['limit'] = limit
                    kg['shown_items'], kg['shown_files'] = exposure(evidence, limit)
                    kg['input_tokens'] = packed.get('kg_input_tokens') if limit else 0
                    kg['delivery'] = ('shown' if limit else 'context_limit' if kg_views else 'no_links')
                    print(f'  [PG] evaluation={validation_round} linked={kg["linked_items"]}/{kg["failed_items"]} '
                          f'coverage={kg["coverage_items"]} static={kg["static_items"]} '
                          f'feedback={kg["delivery"]} limit={limit}', flush=True)
                prompt = packed.pop('prompt')
                (directory / 'prompt.txt').write_text(prompt, encoding='utf-8')
                write_json(directory / 'context.json', packed)
                phase = 'requesting'
                state['phase'] = phase
                record.update(phase=phase, request_started_at=now())
                write_json(directory / 'record.json', record)
                write_json(run_dir / 'run.json', state)
                print(f'  [Attempt {number}; repair {budget_round}/{max_repairs}; retry {response_retry}/{max_response_retries}] requesting code', flush=True)
                call_started = time.monotonic()
                try:
                    response, usage = request_completion(llm, prompt, cache=identity['pipeline'] == 'direct')
                finally:
                    record['llm_seconds'] = time.monotonic() - call_started
                record['usage'] = usage
                (directory / 'response.txt').write_text(response, encoding='utf-8')
                write_json(directory / 'usage.json', usage)
                if number == 0:
                    (run_dir / 'codegen_response.txt').write_text(response, encoding='utf-8')
                guard()
                phase = 'applying'
                feedback = None
                if not response_complete(response, usage):
                    record['response_status'] = usage.get('response_status') or ('empty_response' if not response.strip() else 'incomplete')
                    feedback = usage.get('response_feedback') or (
                        'The last response was empty or truncated. Return complete file blocks; no partial files were applied.')
                else:
                    normalized, audit = normalize_response(response, recover_markdown=study)
                    audit['applied'] = False
                    record['tag_cleanup'] = audit
                    if audit['changed']:
                        (directory / 'cleaned_response.txt').write_text(normalized, encoding='utf-8')
                    write_json(directory / 'tag_cleanup.json', audit)
                    (directory / 'tag_cleanup.txt').write_text(cleanup_report(audit), encoding='utf-8')
                    try:
                        changes = parse_changes(normalized, current_files=files, protected_paths=protected)
                        if study:
                            validate_study_submission(normalized, changes, fixed, initial=budget_round == 0)
                    except ResponseFormatError as error:
                        record['response_status'] = 'format_error'
                        feedback = str(error)
                    else:
                        # Invalidate the published score before replacing the source directory.
                        (run_dir / 'result.json').unlink(missing_ok=True)
                        revision = publish_revision(run_dir, directory, changes, protected)
                        expected_source = revision['source_hashes']
                        record.update(revision, response_status='complete')
                        audit['applied'] = True
                        write_json(directory / 'tag_cleanup.json', audit)
                        (directory / 'tag_cleanup.txt').write_text(cleanup_report(audit), encoding='utf-8')
            if not (directory / 'src').exists():
                shutil.copytree(run_dir / 'src', directory / 'src')
            current_hash = source_digest(expected_source)
            record['source_hash'] = current_hash
            prior_same = next((r['round'] for r in reversed(state['rounds']) if r['source_hash'] == current_hash), None)
            record['repeat_of_round'] = prior_same
            if record['response_status'] == 'complete':
                if validation is None or validation['source_hash'] != current_hash:
                    # A new revision cannot inherit the previous revision's test score.
                    previous, parent_round = validation, validation_round
                    validation, validation_round = None, None
                    record.update(validation=None, validation_round=None)
                    phase = 'evaluating'
                    state['phase'] = phase
                    write_json(run_dir / 'run.json', state)
                    validation_started = time.monotonic()
                    record['evaluation_executed'] = True
                    try:
                        validation = evaluation.evaluate_snapshot(run_dir, identity, directory)
                    finally:
                        record['validation_seconds'] = time.monotonic() - validation_started
                    validation_round = number
                    if edits is not None:
                        record['edit_effect'] = edits.observe(number, directory / 'src', parent_round)
                        if previous is not None:
                            record['edit_effect']['before_passed'] = previous['passed']
                    if previous is not None:
                        record['item_changes'] = {
                            key: [mid for mid, item in previous['items'].items()
                                  if (item['status'] == 'pass') == before
                                  and (validation['items'][mid]['status'] == 'pass') == after]
                            for key, before, after in (('improved', False, True), ('regressed', True, False),
                                                       ('persistent', False, False))}
                    if feedback_level == 3:
                        record['kg_evaluation'] = kg_evaluation(previous, validation, record)
                        if previous is not None:
                            from provenance.review import compare_revision
                            counts, effect = compare_revision(evidence, limit, run_dir / 'src', fixed.get('interface'))
                            record['kg_evaluation'].update(counts)
                            effect.update(record['item_changes'])
                            record['kg_effect'] = effect
                    if paired and number == 0:
                        state['initial_recheck_match'] = validation['passed'] == state['initial_baseline_passed']
                        current = {k: v['status'] == 'pass' for k, v in validation['items'].items()}
                        state['initial_item_recheck_match'] = current == paired.outcomes
                        if not state['initial_item_recheck_match']:
                            if identity.get('initial_policy'):
                                state['initial_recheck_differences'] = sorted(
                                    m for m in current.keys() | paired.outcomes.keys()
                                    if current.get(m) != paired.outcomes.get(m))
                                write_json(directory / 'recheck-mismatch.json', validation)
                                raise ArtifactIntegrityError('Shared initial item results differ on re-evaluation')
                            print('  [Level 2] initial outcomes changed on re-evaluation', flush=True)
                else:
                    feedback = 'The code is unchanged from the previous evaluated version. Diagnose the unresolved failures before another repair.'
            guard()
            candidate_validation, candidate_round = validation, validation_round
            # Capture measured candidate evidence before any interruptible restoration/write.
            record.update(validation=candidate_validation, validation_round=candidate_round)
            if validation is not None and (best_validation is None or validation['passed'] > best_validation['passed']):
                best_validation, best_round = validation, validation_round
            if (record['response_status'] == 'complete' and validation is not None
                    and best_validation is not None and validation['passed'] < best_validation['passed']):
                record['rollback_attempted'] = True
                restored = restore_revision(run_dir, run_dir / 'rounds' / f'{best_round:03d}',
                                            directory / 'restored', protected, best_validation['source_hashes'])
                expected_source = restored['source_hashes']
                record['rollback_to_round'] = best_round
                feedback = (f'The candidate scored {validation["passed"]}/{validation["total"]}, below the best '
                            f'{best_validation["passed"]}/{best_validation["total"]}. CurrentCode was restored '
                            f'to request {best_round + offset}; LatestValidation describes that restored source.')
                validation, validation_round = best_validation, best_round
                print(f'  [Rollback] candidate {candidate_validation["passed"]} -> active {validation["passed"]}; best request {best_round}', flush=True)
                guard()
            record.update(phase='evaluated' if validation is not None else 'response_rejected',
                          validation=candidate_validation, validation_round=candidate_round,
                          active_passed=validation['passed'] if validation else None,
                          active_source_hash=source_digest(expected_source), active_validation_round=validation_round,
                          counts_as_repair=budget_round > 0 and record['response_status'] not in EXEMPT_RESPONSES,
                          format_error=feedback, elapsed_seconds=time.monotonic() - started)
            if study and record['response_status'] in EXEMPT_RESPONSES:
                digest = hashlib.sha256(response.encode('utf-8')).hexdigest()
                rejected[digest] += 1
                record.update(rejected_sha256=digest, rejection_occurrence=rejected[digest])
                if response_retry < max_response_retries:
                    feedback = retry_feedback(record, max_response_retries)
            if validation is not None:
                write_json(directory / 'validation.json', candidate_validation)
                write_json(run_dir / 'result.json', validation)
            record_round(run_dir, state, record)
            if validation and validation['all_passed']:
                return finish_trial(run_dir, state, 'passed', validation)
            print(f'  [Attempt {number}; repairs {state["repairs_used"]}/{max_repairs}] '
                  f'{validation["passed"] if validation else "unknown"}/{state["total"]}; '
                  f'{record["response_status"]}', flush=True)
            if record['response_status'] in EXEMPT_RESPONSES:
                if response_retry >= max_response_retries:
                    return finish_trial(run_dir, state, 'response_retry_limit', validation)
                response_retry += 1
            else:
                budget_round += 1
                response_retry = 0
                rejected.clear()
                if budget_round > max_repairs:
                    break
        return finish_trial(run_dir, state, 'repair_limit', validation)
    except BaseException as error:
        if isinstance(error, KeyboardInterrupt):
            status = 'interrupted'
        elif isinstance(error, ArtifactIntegrityError):
            status, validation = 'integrity_error', None
        elif isinstance(error, ContextBudgetError):
            status = 'context_limit'
        elif phase in ('requesting', 'preparing_input'):
            status = 'api_error'
        else:
            status = 'validation_error'
        if record is not None:
            if getattr(error, 'request_usage', None) is not None:
                record['usage'] = error.request_usage
                write_json(directory / 'usage.json', error.request_usage)
            # Candidate evidence and the currently installed source may differ after rollback.
            # Select active validation by actual bytes, never by the last request number.
            try:
                current_digest = source_digest(snapshot_hashes(run_dir / 'src'))
            except (OSError, ArtifactIntegrityError):
                current_digest = None
            choices = [(validation, validation_round), (best_validation, best_round),
                       (record.get('validation'), record.get('validation_round'))]
            validation, validation_round = next(
                ((value, number) for value, number in choices if value is not None
                 and value['source_hash'] == current_digest and status != 'integrity_error'), (None, None))
            candidate = record.get('validation')
            if candidate and candidate['source_hash'] != record['source_hash']:
                record['validation'] = None
                record['validation_round'] = None
            if record.get('rollback_attempted') and validation is best_validation:
                record['rollback_to_round'] = best_round
            record.update(phase=status, error=str(error),
                          active_passed=validation['passed'] if validation else None,
                          active_source_hash=current_digest, active_validation_round=validation_round,
                          counts_as_repair=budget_round > 0 and record.get('request_started_at') is not None
                          and record.get('response_status') not in EXEMPT_RESPONSES,
                          elapsed_seconds=time.monotonic() - started)
            record_round(run_dir, state, record)
        finish_trial(run_dir, state, status, validation, error)
        if isinstance(error, (KeyboardInterrupt, SystemExit)):
            raise
        return state
