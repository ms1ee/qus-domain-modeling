import importlib.util
import json

import pytest

from artifacts import ResponseFormatError, parse_changes
from test_repair import BAD, GOOD, FakeLLM, code


@pytest.mark.parametrize('body', [
    '@@\n- old = 1\n+ new = 2\n',
    '@@ -1,2 +1,2 @@\n-def add(a,b): return 0\n+def add(a,b): return a+b\n',
    '*** Begin Patch\n*** Update File: src/a.py\n+value=1\n*** End Patch',
    '--- a/src/a.py\n+++ b/src/a.py\n@@\n-x=0\n+x=1',
])
def test_diff_inside_file_block_is_rejected(body):
    with pytest.raises(ResponseFormatError, match='patch|diff'):
        parse_changes(f'<file path="src/a.py">{body}</file>', current_files={}, protected_paths=set())


def test_patch_text_inside_python_string_is_preserved():
    source = 'EXAMPLE = """\n@@\n-old\n+new\n"""\n'
    parsed = parse_changes(f'<file path="src/a.py">{source}</file>', current_files={}, protected_paths=set())
    assert parsed['updates']['src/a.py'] == source


def test_patch_string_with_unrelated_syntax_error_is_not_a_format_error():
    source = 'EXAMPLE = """\n@@\n-old\n+new\n"""\ndef broken(:\n'
    parsed = parse_changes(f'<file path="src/a.py">{source}</file>', current_files={}, protected_paths=set())
    assert parsed['updates']['src/a.py'] == source


def telemetry():
    assert importlib.util.find_spec('telemetry') is not None, 'usage/failure accounting is missing'
    import telemetry as module
    return module


def test_partial_usage_keeps_known_subtotals_and_unknown_count():
    result = telemetry().usage_totals([
        {'input_tokens': 100, 'output_tokens': 20, 'reasoning_tokens': 5},
        {'input_tokens': None, 'output_tokens': None, 'reasoning_tokens': None},
        {'input_tokens': 30, 'output_tokens': 10, 'reasoning_tokens': 0},
    ])
    assert result['input_tokens'] is None and result['output_tokens'] is None
    assert result['input_tokens_known'] == 130 and result['output_tokens_known'] == 30
    assert result['reasoning_tokens_known'] == 5
    assert result['token_usage_missing_requests'] == 1
    assert result['usage_request_count'] == 3 and result['token_usage_complete'] is False


@pytest.mark.parametrize('status,message,expected', [
    ('error', 'SyntaxError: invalid syntax', 'syntax_error'),
    ('error', 'ImportError: attempted relative import', 'import_error'),
    ('error', 'ERROR collecting tests/test_a.py', 'collection_error'),
    ('timeout', 'SyntaxError in untrusted stdout', 'timeout'),
    ('fail', 'E assert 3 == 4', 'assertion_failure'),
    ('fail', "AttributeError: no attribute 'x'", 'runtime_error'),
    ('skip', 'SKIPPED', 'skipped'),
])
def test_failure_categories(status, message, expected):
    assert telemetry().failure_category({'status': status, 'message': message}) == expected


def run_trial(tmp_path, responses, budget=1, retries=3, name='trial'):
    import generate
    llm = FakeLLM(responses)
    directory = tmp_path / name
    state = generate.run_once(llm, '44', 'Add integers.', False, directory,
                              max_repairs=budget, max_response_retries=retries, feedback_level=1)
    return llm, directory, state


@pytest.mark.parametrize('rejected', ['', '<file path="src/calculator.py">@@\n-old\n+new</file>'])
def test_rejected_reply_does_not_spend_repair_budget(tiny_benchmark, tmp_path, rejected):
    llm, directory, state = run_trial(tmp_path, [BAD, rejected, GOOD])
    assert state['status'] == 'passed' and state['repairs_used'] == 1
    assert len(llm.prompts) == 3 and state['code_request_count'] == 3
    assert state['response_rejection_count'] == 1 and state['response_retry_count'] == 1
    assert state['evaluation_count'] == 2 and state['code_change_count'] == 2
    assert [r['budget_round'] for r in state['rounds']] == [0, 1, 1]
    assert (directory / 'rounds/001/src/calculator.py').read_text().strip() == 'def add(a,b): return 0'


def test_initial_retry_is_not_a_repair_and_is_bounded(tiny_benchmark, tmp_path):
    llm, _, state = run_trial(tmp_path, ['', GOOD], budget=0)
    assert state['status'] == 'passed' and state['repairs_used'] == 0
    assert len(llm.prompts) == 2 and state['initial_passed'] == 1
    llm, directory, state = run_trial(tmp_path, [''], budget=10, retries=3, name='exhausted')
    assert len(llm.prompts) == 4 and state['status'] == 'response_retry_limit'
    assert state['repairs_used'] == 0 and state['final_passed'] is None
    assert not (directory / 'result.json').exists()


def two_items(benchmark):
    root = benchmark / '44/evaluation'
    (root / 'test_sum.py').write_text('from src.calculator import add\ndef test_a(): assert add(2,3)==5\ndef test_b(): assert add(1,1)==2\n')
    (root / 'detailed_test_plan.json').write_text(json.dumps([
        {'metric': f'{n}.1 Addition', 'type': 'unit_test', 'testcases': [
            {'test_command': f'pytest evaluation/test_sum.py::test_{letter}'}]}
        for n, letter in enumerate(('a', 'b'), 1)]))


def test_regression_restores_best_but_preserves_candidate_and_feedback_level(tiny_benchmark, tmp_path):
    two_items(tiny_benchmark)
    llm, directory, state = run_trial(tmp_path, [code('5'), BAD, code('5')], budget=2)
    assert state['final_passed'] == state['best_passed'] == 1
    assert state['rollback_count'] == 1 and state['evaluation_count'] == 2
    assert state['rounds'][1]['passed'] == 0 and state['rounds'][1]['active_passed'] == 1
    assert state['rounds'][1]['rollback_to_round'] == 0
    assert 'return 0' in (directory / 'rounds/001/src/calculator.py').read_text()
    assert 'return 5' in (directory / 'src/calculator.py').read_text()
    current = llm.prompts[2].split('<CurrentCode>')[1].split('</CurrentCode>')[0]
    assert 'return 5' in current and 'return 0' not in current
    assert 'rollback_to_round' in llm.prompts[2]
    assert 'AssertionError' not in llm.prompts[2] and 'test_a' not in llm.prompts[2]
    result = json.loads((directory / 'result.json').read_text())
    assert result['source_hash'] == state['source_hash']
    assert result['failure_counts'] == {'assertion_failure': 1}


def test_last_repair_rollback_keeps_matching_final_source_and_score(tiny_benchmark, tmp_path):
    two_items(tiny_benchmark)
    _, directory, state = run_trial(tmp_path, [code('5'), BAD], budget=1)
    result = json.loads((directory / 'result.json').read_text())
    assert state['final_passed'] == result['passed'] == 1
    assert state['final_round'] == 0 and state['last_attempt'] == 1
    assert state['final_passed'] != state['rounds'][-1]['passed']
    assert 'return 5' in (directory / 'src/calculator.py').read_text()


def test_equal_score_keeps_candidate(tiny_benchmark, tmp_path):
    two_items(tiny_benchmark)
    _, directory, state = run_trial(tmp_path, [code('5'), code('2')], budget=1)
    assert state['rollback_count'] == 0 and state['final_passed'] == 1
    assert 'return 2' in (directory / 'src/calculator.py').read_text()


def test_rollback_restores_deleted_files_and_removes_new_files(tiny_benchmark, tmp_path):
    two_items(tiny_benchmark)
    initial = code('5') + '<file path="src/helper.py">value=7</file>'
    candidate = BAD + '<delete path="src/helper.py"/><file path="src/extra.py">value=0</file>'
    _, directory, state = run_trial(tmp_path, [initial, candidate])
    assert state['rollback_count'] == 1
    assert (directory / 'src/helper.py').read_text() == 'value=7'
    assert not (directory / 'src/extra.py').exists()
    assert (directory / 'rounds/001/src/extra.py').exists()
    assert (directory / 'src/subway_data.json').read_bytes() == (tiny_benchmark / '44/src/subway_data.json').read_bytes()


def test_corrupted_best_snapshot_is_not_restored(tiny_benchmark, tmp_path):
    import generate
    two_items(tiny_benchmark)
    directory = tmp_path / 'trial'
    llm = FakeLLM([code('5'), BAD])
    chat = llm.chat
    def tamper(prompt):
        reply = chat(prompt)
        if len(llm.prompts) == 2:
            (directory / 'rounds/000/src/calculator.py').write_text('tampered')
        return reply
    llm.chat = tamper
    state = generate.run_once(llm, '44', 'Add.', False, directory, max_repairs=1)
    assert state['status'] == 'integrity_error' and state['final_passed'] is None
    assert not (directory / 'result.json').exists()


def test_partial_usage_and_counts_reach_json_and_csv(tiny_benchmark, tmp_path):
    import csv
    import generate
    import evaluate
    missing = ('', {'response_status': 'protocol_error', 'response_complete': False,
                    'input_tokens': None, 'output_tokens': None, 'http_attempts': 1})
    directory = tmp_path / 'runs/44-vanilla-direct-iter-0'
    state = generate.run_once(FakeLLM([BAD, missing]), '44', 'Add.', False, directory, max_repairs=1)
    assert state['status'] == 'repair_limit'
    rows = evaluate.collect_results(directory.parent)
    evaluate.summarize(directory.parent, rows)
    row = json.loads((directory.parent / 'summary.json').read_text())[0]
    assert row['input_tokens'] is None and row['input_tokens_known'] == 100
    assert row['output_tokens_known'] == 20 and row['token_usage_missing_requests'] == 1
    assert row['code_request_count'] == 2 and row['evaluation_count'] == 1
    assert row['failure_counts'] == {'assertion_failure': 1}
    csvrow = next(csv.DictReader((directory.parent / 'summary.csv').open()))
    assert csvrow['input_tokens'] == '' and csvrow['input_tokens_known'] == '100'


def test_repeated_source_does_not_count_as_a_new_evaluation(tiny_benchmark, tmp_path):
    _, _, state = run_trial(tmp_path, [BAD], budget=2)
    assert state['code_request_count'] == 3 and state['code_change_count'] == 1
    assert state['evaluation_count'] == 1 and state['repairs_used'] == 2


def test_syntax_errors_without_patch_markers_still_reach_evaluation(tiny_benchmark, tmp_path):
    _, _, state = run_trial(tmp_path, ['<file path="src/calculator.py">def add(:</file>'], budget=0)
    assert state['rounds'][0]['response_status'] == 'complete'
    assert state['failure_counts'] == {'syntax_error': 1}


def test_failure_categories_count_items_not_duplicate_test_cases():
    items = {'a': {'status': 'error', 'cases': [
        {'status': 'error', 'message': 'ImportError: missing'},
        {'status': 'error', 'message': 'ImportError: missing'}]},
        'b': {'status': 'pass', 'cases': []}}
    assert telemetry().failure_counts(items) == {'import_error': 1}


def test_rollback_preserves_crlf_source_bytes(tiny_benchmark, tmp_path):
    two_items(tiny_benchmark)
    _, directory, state = run_trial(tmp_path, [code('5').replace('\n', '\r\n'), BAD])
    assert state['status'] == 'repair_limit' and state['rollback_count'] == 1
    original = (directory / 'rounds/000/src/calculator.py').read_bytes()
    assert b'\r\n' in original
    assert (directory / 'src/calculator.py').read_bytes() == original


def test_response_retry_count_resets_after_each_charged_step(tiny_benchmark, tmp_path):
    llm, _, state = run_trial(tmp_path, ['', BAD, '', BAD], budget=1, retries=1)
    assert state['status'] == 'repair_limit' and len(llm.prompts) == 4
    assert [r['response_retry'] for r in state['rounds']] == [0, 1, 0, 1]
    assert [r['budget_round'] for r in state['rounds']] == [0, 0, 1, 1]
    assert state['repairs_used'] == 1 and state['response_retry_count'] == 2


def test_interrupt_after_rollback_keeps_candidate_and_active_evidence(tiny_benchmark, tmp_path, monkeypatch):
    import repair
    two_items(tiny_benchmark)
    original = repair.write_json
    def interrupt_after_restore(path, value):
        if path.name == 'validation.json' and path.parent.name == '001':
            raise KeyboardInterrupt()
        return original(path, value)
    monkeypatch.setattr(repair, 'write_json', interrupt_after_restore)
    with pytest.raises(KeyboardInterrupt):
        run_trial(tmp_path, [code('5'), BAD])
    state = json.loads((tmp_path / 'trial/run.json').read_text())
    result = json.loads((tmp_path / 'trial/result.json').read_text())
    assert state['status'] == 'interrupted'
    assert state['final_passed'] == result['passed'] == 1 and state['final_round'] == 0
    assert state['rounds'][1]['passed'] == 0 and state['rounds'][1]['validation_round'] == 1
    assert state['evaluation_count'] == 2 and state['evaluation_failure_counts'] == {'assertion_failure': 3}
