"""Level 3 uses just this trial's current tested revision and the L2 information boundary."""
import json

import pytest

from conftest import completion
from test_batch import batch_repo, execute, DOMAIN
from test_feedback import section, FIXED, VALIDATION, HISTORY
from test_repair import FakeLLM, BAD, GOOD, code

PRD = """## 2. Requirements
### 2.1 Addition
- Add integers
- Add decimal numbers
- Display a receipt
## 4. Examples
- Add outside chapter
"""


def benchmark(root, task='44', variant='vanilla'):
    base = root / task
    (base / f'{variant}_PRD.md').write_text(PRD)
    (base / f'{variant}_log.json').write_text('DO_NOT_READ_ANNOTATIONS')
    tests = base / 'evaluation/tests'
    tests.mkdir()
    (tests / 'test_private.py').write_text(
        'from src.calculator import add\n'
        'def test_hidden_positive(): assert add(2, 3) == 5\n'
        'def test_hidden_other(): assert add(2, 2) == 4\n')
    plan = [{'metric': f'6.{i} SECRET_METRIC', 'type': 'unit_test', 'testcases': [
        {'test_command': f'pytest evaluation/tests/test_private.py::test_hidden_{name}'}]}
        for i, name in enumerate(('positive', 'other'), 1)]
    (base / 'evaluation/detailed_test_plan.json').write_text(json.dumps(plan))


def artifact(path):
    return json.loads(path.read_text())


def test_l3_batch_delivers_only_current_evidence_both_models_and_pipelines(batch_repo, endpoint):
    repo, env = batch_repo
    benchmark(repo / 'benchmark', variant='consistent_defect')
    responses = [BAD, GOOD, DOMAIN, BAD, GOOD] * 2
    with endpoint([(200, completion(text)) for text in responses]) as (url, requests):
        env['LMSTUDIO_API_BASE'] = url
        result = execute(repo, env, '--projects', '44', '--pipeline', 'both', '--feedback-level', '3',
                         '--prd', 'consistent_defect', '--max-repairs', '1')
    assert result.returncode == 0, result.stdout + result.stderr
    assert len(requests) == 10
    for i, request in enumerate(requests):
        prompt = request['messages'][-1]['content']
        assert ('<Provenance>' in prompt) == (i % 5 in (1, 4))
        for hidden in ('test_private', 'test_hidden', 'SECRET_METRIC', 'DO_NOT_READ_ANNOTATIONS',
                       'assert 0 == 5', 'evaluation/tests', 'Traceback'):
            assert hidden not in prompt
        if '<Provenance>' in prompt:
            assert section(prompt, 'LatestValidation')['items']['6.1'] == {'status': 'fail'}
            block = prompt.split('<Provenance>')[1].split('</Provenance>')[0]
            assert 'calculator.py::add' in block and 'Add integers' in block
            assert block.count('Add integers') == 1 and 'Add outside chapter' not in block
            assert '6.1' in block and '6.2' in block and 'coverage' in block
    batch = repo / 'output/batches/fixture'
    manifest = artifact(batch / 'manifest.json')
    assert manifest['feedback_level'] == 3 and manifest['kg_policy']
    rows = artifact(batch / 'summary.json')
    assert len(rows) == 4
    for row in rows:
        assert row['kg_policy'] == manifest['kg_policy']
        assert row['passed'] == row['total'] == 2 and row['repairs_used'] == 1
        assert row['evaluation_count'] == 2 and row['code_request_count'] == 2
        assert row['kg_build_count'] == row['kg_feedback_count'] == 1
        assert row['kg_seconds'] > 0 and row['kg_feedback_rate'] == 1
        assert row['kg_linked_items'] == row['kg_failed_items'] == row['kg_coverage_items'] == 2


def test_restored_code_format_retries_and_unchanged_code_reuse_correct_evidence(tiny_benchmark, tmp_path):
    from generate import run_once
    benchmark(tiny_benchmark)
    model = FakeLLM([code('4'), BAD, 'bad response', code('4'), GOOD])
    run = tmp_path / 'trial'
    state = run_once(model, '44', PRD, False, run, feedback_level=3, max_repairs=3)
    assert state['status'] == 'passed' and state['rollback_count'] == 1
    assert state['kg_build_count'] == 1 and state['kg_feedback_count'] == 4
    assert state['evaluation_count'] == 3
    for n in (1, 2, 3, 4):
        d = run / 'rounds' / f'{n:03d}'
        pg = artifact(d / 'kg.json')
        assert pg['source_hash'] == state['rounds'][0]['source_hash'] and pg['validation_round'] == 0
        assert [b['metric'] for b in pg['failing']] == ['6.1']
        assert artifact(d / 'context.json')['kg_limit'] == 8
        assert 'return 4' in model.prompts[n]
    assert not (run / 'rounds/000/kg.json').exists()


@pytest.mark.parametrize('bad,static', [
    ('import missing_hidden_module\ndef calculate_add(a,b): return 0', True),
    ('def add(: pass', False)])
def test_uncollectable_code_falls_back_without_leaking_error_details(tiny_benchmark, tmp_path, bad, static):
    from generate import run_once
    benchmark(tiny_benchmark)
    # The upstream static resolver suppresses common attribute names such as set.add.
    tests = tiny_benchmark / '44/evaluation/tests/test_private.py'
    tests.write_text(tests.read_text().replace('import add', 'import calculate_add as add'))
    model = FakeLLM([f'<file path="src/calculator.py">\n{bad}\n</file>', GOOD.replace('add(', 'calculate_add(')])
    state = run_once(model, '44', PRD, False, tmp_path / 'trial', feedback_level=3, max_repairs=1)
    assert state['status'] == 'passed'
    assert state['kg_failed_items'] == 2 and state['kg_coverage_items'] == 0
    assert state['kg_static_items'] == (2 if static else 0)
    assert state['kg_feedback_rate'] == (1 if static else 0)
    prompt = model.prompts[1]
    assert ('<Provenance>' in prompt) == static
    if static:
        block = prompt.split('<Provenance>')[1].split('</Provenance>')[0]
        assert 'static' in block and '::calculate_add' in block and 'coverage' not in block
    assert 'test_hidden' not in prompt and 'SyntaxError' not in prompt and 'ModuleNotFoundError' not in prompt
    assert section(prompt, 'RepairHistory')[0]['failed_items'] == {'6.1': 'fail', '6.2': 'fail'}


def test_new_source_gets_new_graph_and_no_kg_on_level_two(tiny_benchmark, tmp_path):
    from generate import run_once
    benchmark(tiny_benchmark)
    bad2 = '<file path="src/calculator.py">\ndef add(a,b): return receipt()\ndef receipt(): return 1\n</file>'
    for level in [2, 3]:
        run = tmp_path / str(level)
        model = FakeLLM([BAD, bad2, GOOD])
        state = run_once(model, '44', PRD, False, run, feedback_level=level, max_repairs=2)
        assert state['status'] == 'passed'
        if level == 2:
            assert not any('<Provenance>' in p for p in model.prompts)
            assert not list(run.rglob('kg.json'))
        else:
            assert state['kg_build_count'] == 2
            assert '::receipt' not in model.prompts[1] and '::receipt' in model.prompts[2]
            assert artifact(run / 'rounds/002/kg.json')['validation_round'] == 1


def test_kg_fitting_keeps_full_code_and_l2_history():
    from context import fit_prompt
    def preflight(prompt):
        return {'tokens': 100000 if 'BIG' in prompt else 110, 'runtime': {'context_length': 32768}}
    for small in ('SHORT', 'BIG'):
        packed = fit_prompt(FIXED, {'src/x.py': 'CODE'}, VALIDATION, HISTORY,
                            feedback_level=3, preflight=preflight,
                            kg_views={8: 'BIG', 3: 'BIG', 1: small})
        assert packed['kg_limit'] == (1 if small == 'SHORT' else 0)
        assert ('<Provenance>' in packed['prompt']) == (small == 'SHORT')
        assert 'CODE' in packed['prompt'] and 'OLD_METRIC' in packed['prompt']
        assert 'BIG' not in packed['prompt'] and packed['omissions']


def test_repeated_pytest_node_cannot_borrow_another_commands_coverage(tmp_path):
    """Projects 29 and 44 reuse a pytest node across different metrics."""
    from provenance.evidence import build_evidence, render
    (tmp_path / 'src').mkdir()
    (tmp_path / 'src/shop.py').write_text('def receipt(): return 0\ndef lottery(): return 1\n')
    tests = tmp_path / 'evaluation/tests'
    tests.mkdir(parents=True)
    (tests / 'test_one.py').write_text('def test_private(): receipt()\n')
    node = 'evaluation/tests/test_one.py::test_private'
    def case(status, line):
        return {'node': node, 'status': status, 'pg_lines': {'shop.py': [line]} if line else {}}
    validation = {'source_hash': 'example', 'items': {
        '1': {'status': 'fail', 'cases': [case('fail', 2), case('pass', 1)]},
        '2': {'status': 'timeout', 'cases': [case('timeout', None)]},
        '3': {'status': 'skip', 'cases': [case('skip', None)]}}}
    graph = build_evidence(tmp_path, tmp_path, {'prd': '## 2. Rules\n- Lottery\n- Receipt'}, validation, 0)
    a, b, c = graph['failing']
    assert a['coverage'] == ['shop.py::lottery'] and not a['static']
    for block in (b, c):
        assert block['coverage'] == [] and block['static'] == ['shop.py::receipt']
        assert block['linked_items'][0]['text'] == 'Receipt'
    assert 'test_private' not in render(graph, 8)


def test_domain_terms_link_only_in_the_matching_modeling_trial(tmp_path):
    from provenance.evidence import build_evidence, render
    (tmp_path / 'src').mkdir()
    (tmp_path / 'src/items.py').write_text('class Order:\n    def cost(self): return 0\n')
    validation = {'source_hash': 'example', 'items': {'3.2': {'status': 'fail', 'cases': [
        {'node': 'test_private', 'status': 'fail', 'pg_lines': {'items.py': [2]}}]}}}
    fixed = {'prd': '## 2. Rules\n- Shipping 100\n- Shipping 200\n- Tax\n- Refund\n- Bank\n- Day'}
    domain = {'classes': [{'name': 'Order', 'attributes': [{'name': 'shipping'}]}]}
    modeled = build_evidence(tmp_path, tmp_path, dict(fixed, domain_model=json.dumps(domain)), validation, 0)
    assert 'Possible numeric conflict' in render(modeled, 8)
    assert 'Possible numeric conflict' not in render(modeled, 1)
    assert 'items.py::Order' in render(modeled, 8)
    for raw in ('', '{broken', '{"classes": [1]}'):
        direct = build_evidence(tmp_path, tmp_path, dict(fixed, domain_model=raw), validation, 0)
        assert render(direct, 8) == ''


def test_kg_summary_separates_historical_level_three(tmp_path, capsys):
    from repair import evaluation
    from experiment import KG_POLICY
    prior = {'task': '44', 'prd': 'vanilla', 'pipeline': 'direct', 'iter': 0, 'feedback_level': 3,
             'passed': 0, 'total': 1, 'items': {}, 'status': 'repair_limit'}
    evaluation.summarize(tmp_path, [prior, dict(prior, kg_policy=KG_POLICY, passed=1, status='passed')])
    output = capsys.readouterr().out
    assert '50.0%' not in output and '100.0%' in output and ' 0.0%' in output
    assert KG_POLICY in output


@pytest.mark.parametrize('responses,limit', [([GOOD], 10), (['', BAD], 0)])
def test_no_repair_request_never_builds_or_counts_evidence(tiny_benchmark, tmp_path, responses, limit):
    from generate import run_once
    benchmark(tiny_benchmark)
    model = FakeLLM(responses)
    trial = tmp_path / 'trial'
    state = run_once(model, '44', PRD, False, trial, feedback_level=3, max_repairs=limit)
    assert state['status'] == ('passed' if limit else 'repair_limit')
    assert state['evaluation_count'] == 1
    assert state['kg_build_count'] == state['kg_request_count'] == state['kg_feedback_count'] == 0
    assert state['kg_feedback_rate'] is None and not list(trial.rglob('kg.json'))
    assert all('<Provenance>' not in prompt for prompt in model.prompts)
