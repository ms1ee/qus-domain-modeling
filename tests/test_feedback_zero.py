"""No test-directed repair at level 0, but output-format retries still work."""
import json

import pytest

from conftest import completion
from test_batch import DOMAIN, batch_repo, execute
from test_feedback import FIXED, HISTORY, VALIDATION, section
from test_repair import BAD, GOOD, FakeLLM


@pytest.mark.parametrize('modeling', [False, True])
@pytest.mark.parametrize('candidate,passed', [(BAD, 0), (GOOD, 1)])
def test_zero_evaluates_first_candidate_once_after_output_retries(
        tiny_benchmark, tmp_path, modeling, candidate, passed):
    from generate import run_once
    model = FakeLLM(([DOMAIN] if modeling else []) + ['', 'invalid file blocks', candidate, GOOD])
    directory = tmp_path / 'trial'
    state = run_once(model, '44', 'Add two integers.', modeling, directory,
                     feedback_level=0, max_repairs=30)
    assert state['status'] == ('passed' if passed else 'repair_limit')
    assert state['max_repairs'] == state['repairs_used'] == 0
    assert state['code_request_count'] == 3
    assert state['modeling_request_count'] == int(modeling)
    assert len(model.prompts) == 3 + int(modeling)
    assert state['response_retry_count'] == state['response_rejection_count'] == 2
    assert state['code_change_count'] == state['evaluation_count'] == 1
    assert state['initial_passed'] == state['best_passed'] == state['final_passed'] == passed
    assert [r['evaluation_executed'] for r in state['rounds']] == [False, False, True]
    assert all(r['budget_round'] == 0 and not r['counts_as_repair'] for r in state['rounds'])
    result = json.loads((directory / 'result.json').read_text())
    assert result['feedback_level'] == 0 and result['passed'] == passed
    code_prompts = model.prompts[int(modeling):]
    for prompt in code_prompts:
        assert section(prompt, 'RepairHistory') == []
        assert section(prompt, 'LatestValidation') == {'feedback_enabled': False}
        assert 'test_sum.py' not in prompt
        if modeling:
            assert 'Calculator' in prompt
    assert section(code_prompts[0], 'RepairHistory') == []
    assert '<ResponseFeedback>' in code_prompts[1] and '<ResponseFeedback>' in code_prompts[2]


@pytest.mark.parametrize('retries', [0, 3])
def test_zero_output_retry_exhaustion_keeps_scores_unmeasured(tiny_benchmark, tmp_path, retries):
    from generate import run_once
    model = FakeLLM([''])
    directory = tmp_path / 'trial'
    state = run_once(model, '44', 'Add.', False, directory, feedback_level=0,
                     max_response_retries=retries)
    assert state['status'] == 'response_retry_limit'
    assert state['code_request_count'] == len(model.prompts) == retries + 1
    assert state['max_response_retries'] == retries and state['max_repairs'] == 0
    assert state['repairs_used'] == state['evaluation_count'] == state['code_change_count'] == 0
    assert state['initial_passed'] is state['best_passed'] is state['final_passed'] is None
    assert state['input_tokens_known'] == 100 * (retries + 1)
    assert not (directory / 'result.json').exists()


def test_zero_never_projects_test_evidence_even_if_supplied():
    from context import build_prompt, fit_prompt
    prompt = build_prompt(FIXED, {'src/main.py': 'CURRENT_CODE'}, VALIDATION, HISTORY,
                          feedback_level=0, format_error='FORMAT_FEEDBACK')
    assert section(prompt, 'LatestValidation') == {'feedback_enabled': False}
    assert section(prompt, 'RepairHistory') == []
    assert 'CURRENT_CODE' in prompt and 'FORMAT_FEEDBACK' in prompt
    for secret in ('METRIC_', 'OLD_METRIC', 'hidden_value', 'test_hidden', 'previous.py'):
        assert secret not in prompt
    packed = fit_prompt(FIXED, {}, VALIDATION, HISTORY, feedback_level=0,
                        preflight=lambda p: {'tokens': 100, 'runtime': {'context_length': 32768}})
    assert packed['history_mode'] == 'none' and packed['omissions'] == []


@pytest.mark.parametrize('precreated', [False, True])
def test_low_level_controller_cannot_reenable_repairs_at_zero(tiny_benchmark, tmp_path, precreated):
    from repair import run_trial
    from session import create_state
    from artifacts import snapshot_hashes
    directory = tmp_path / 'trial'
    (directory / 'src').mkdir(parents=True)
    model = FakeLLM([BAD, GOOD])
    identity = {'task': '44', 'prd': 'vanilla', 'pipeline': 'direct',
                'iter': 0, 'model': 'fixture', 'feedback_level': 0}
    initial = (create_state(directory, identity, max_repairs=10,
                            inputs={'benchmark': snapshot_hashes(tiny_benchmark / '44')}, settings={})
               if precreated else None)
    state = run_trial(model, identity=identity, fixed={**FIXED, 'provided_files': {}},
                      run_dir=directory, max_repairs=10, state=initial)
    assert state['max_repairs'] == 0 and state['final_passed'] == 0
    assert state['evaluation_count'] == len(model.prompts) == 1


@pytest.mark.parametrize('budget', [0, 10, 30])
def test_zero_dry_run_reports_effective_budget_and_keeps_retry_default(batch_repo, budget):
    repo, env = batch_repo
    result = execute(repo, env, '--feedback-level', '0', '--max-repairs', str(budget),
                     '--dry-run', cli_defaults=True)
    assert result.returncode == 0, result.stderr
    plan = json.loads(result.stdout)
    assert plan['feedback_level'] == plan['max_repairs'] == 0
    assert plan['max_response_retries'] == 3
    assert plan['iters'] == 3 and plan['seeds'] == [42, 43, 44]
    assert plan['pipelines'] == ['direct', 'modeling']
    assert not (repo / 'output').exists()


def test_zero_batch_keeps_both_models_pipelines_and_seeds_independent(batch_repo, endpoint):
    repo, env = batch_repo
    responses = []
    for _ in range(2):
        for modeling in [False, True]:
            for _ in range(2):
                responses.extend(([DOMAIN] if modeling else []) + ['invalid file blocks', BAD])
    with endpoint([(200, completion(r)) for r in responses]) as (url, requests):
        env['LMSTUDIO_API_BASE'] = url
        result = execute(repo, env, '--projects', '44', '--pipeline', 'both', '--iters', '2',
                         '--feedback-level', '0', '--max-repairs', '10')
    assert result.returncode == 0, result.stdout + result.stderr
    assert len(requests) == 20 and len({r['model'] for r in requests}) == 8
    assert {r['seed'] for r in requests} == {42, 43}
    batch = repo / 'output/batches/fixture'
    manifest = json.loads((batch / 'manifest.json').read_text())
    assert manifest['max_repairs'] == manifest['feedback_level'] == 0
    assert manifest['max_response_retries'] == 3
    rows = json.loads((batch / 'summary.json').read_text())
    assert len(rows) == 8
    for row in rows:
        assert row['feedback_level'] == row['max_repairs'] == row['repairs_used'] == 0
        assert row['passed'] == 0 and row['status'] == 'repair_limit'
        assert row['code_request_count'] == 2 and row['response_retry_count'] == 1
        assert row['evaluation_count'] == 1
    for path in (repo / 'output').glob('*/*/*/run.json'):
        state = json.loads(path.read_text())
        assert state['settings']['feedback_level'] == 0
        assert state['max_repairs'] == 0 and state['repairs_used'] == 0
        assert 'Max repairs after initial generation: 0' in (path.parent.parent / 'gen.config').read_text()


def test_zero_exhausted_output_retries_continue_to_next_model(batch_repo, endpoint):
    repo, env = batch_repo
    with endpoint([(200, completion(''))]) as (url, requests):
        env['LMSTUDIO_API_BASE'] = url
        result = execute(repo, env, '--projects', '44', '--feedback-level', '0')
    assert result.returncode == 0, result.stdout + result.stderr
    assert len(requests) == 8
    rows = json.loads((repo / 'output/batches/fixture/summary.json').read_text())
    assert len(rows) == 2
    assert all(r['status'] == 'response_retry_limit' and r['passed'] is None for r in rows)
    assert all(r['evaluation_count'] == 0 and r['code_request_count'] == 4 for r in rows)
