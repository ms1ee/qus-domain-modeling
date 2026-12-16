"""Public submission format checks for the shared initial and its repair arms."""
import json

import pytest

import generate
import initial
from config import BENCHMARKS
from test_repair import FakeLLM, BAD, GOOD


def block(path, text):
    return f'<file path="src/{path}">{text}</file>'


def fence(path, text):
    return f'```python\n# src/{path}\n{text}\n```'


@pytest.fixture
def control(tiny_benchmark, tmp_path, monkeypatch):
    monkeypatch.setitem(BENCHMARKS['44'], 'interface', 'calculator\n  add(a,b)\nhelpers\n  f()')
    path = tmp_path/'source'/'trial'
    prd = (tiny_benchmark/'44/vanilla_PRD.md').read_text()

    def run(*responses, limit=3):
        model = FakeLLM(responses)
        state = generate.run_once(model, '44', prd, False, path, feedback_level=0,
                                  neutral_initial=True, max_response_retries=limit)
        return model.prompts, state, path
    return run


def test_recover_only_first_complete_submission_without_stitching(control):
    a = fence('calculator.py', 'def add(a,b): return a+b')
    b = fence('helpers/__init__.py', 'def f(): pass')
    reply = a + '\n\n' + b
    prompts, state, path = control(a, b, reply, BAD)
    assert state['final_passed'] == 1 and state['initial_round'] == 2
    assert state['evaluation_count'] == 1 and state['response_retry_count'] == 2
    assert 'src/helpers.py' in prompts[1].split('<ResponseFeedback>')[1]
    assert 'src/calculator.py' in prompts[2].split('<ResponseFeedback>')[1]
    assert all('<LatestValidation>' not in p and 'test_sum' not in p for p in prompts)
    assert not (path/'rounds/000/src/calculator.py').exists()
    assert not (path/'rounds/001/src/helpers').exists()
    assert (path/'src/calculator.py').read_text() == '# src/calculator.py\ndef add(a,b): return a+b\n'
    assert (path/'rounds/002/response.txt').read_text() == reply
    audit = json.loads((path/'rounds/002/tag_cleanup.json').read_text())
    assert audit['applied'] and audit['markdown_paths'] == ['src/calculator.py', 'src/helpers/__init__.py']
    assert audit['raw_sha256'] != audit['cleaned_sha256']


@pytest.mark.parametrize('bad', [
    fence('calculator.py', 'pass') + '\n' + block('helpers.py', 'pass'),
    fence('calculator.py', 'pass') + '\n' + fence('calculator.py', 'pass'),
    'Unrelated text\n' + fence('calculator.py', 'pass'),
    fence('calculator.py', '# src/other.py\npass'),
    fence('calculator.py', 'pass')[:-2],
    fence('../calculator.py', 'pass'),
    fence('calculator.py', '@@ -1 +1 @@\n+pass'),
    fence('calculator.py', 'pass').replace('# src/calculator.py\n', ''),
    block('calculator.py', '<!-- init -->'),
    block('calculator.py', '<content>\npass\n</content>'),
])
def test_ambiguous_or_unsafe_submission_never_published(control, bad, monkeypatch):
    monkeypatch.setitem(BENCHMARKS['44'], 'interface', 'calculator\n  add(a,b)')
    _, state, path = control(bad, limit=0)
    assert state['status'] == 'response_retry_limit' and state['evaluation_count'] == 0
    assert not (path/'src/calculator.py').exists()


@pytest.mark.parametrize('language', ['xml', 'text', 'python'])
def test_outer_fence_around_valid_tagged_files_remains_acceptable(control, language):
    text = (f'Here are the files.\n```{language}\n<!-- File src/calculator.py -->\n' + GOOD
            + '\n\n' + block('helpers.py', 'pass') + '\n```')
    _, state, path = control(text, limit=0)
    assert state['final_passed'] == 1
    assert (path/'src/helpers.py').read_text() == 'pass'


def test_html_feedback_repetition_and_real_python_literal(control):
    bad = block('helpers.py', '<!-- placeholder -->') + GOOD
    ok = block('helpers.py', '# <!-- comment -->\ntext = """\n<!-- example -->\n"""') + GOOD
    prompts, state, path = control(bad, bad, bad, ok)
    assert state['final_passed'] == 1 and state['response_rejection_count'] == 3
    assert len(set(prompts)) == 4 and 'HTML' in prompts[1] and 'src/helpers.py' in prompts[1]
    assert 'identical' in prompts[2] and '3/3' in prompts[3]
    assert [r['rejection_occurrence'] for r in state['rounds'][:3]] == [1, 2, 3]
    assert '<!-- example -->' in (path/'src/helpers.py').read_text()


def test_empty_responses_are_bounded_and_unscored(control):
    prompts, state, path = control('')
    assert state['status'] == 'response_retry_limit' and state['repairs_used'] == 0
    assert len(prompts) == len(set(prompts)) == 4 and 'empty' in prompts[1].lower()
    assert state['final_passed'] is None and not (path/'result.json').exists()


def test_syntax_error_still_graded_and_single_file_repair_allowed(control, tiny_benchmark, tmp_path):
    _, base, path = control(block('helpers.py', 'pass') + block('calculator.py', 'def broken(:'))
    assert base['final_passed'] == 0 and base['response_rejection_count'] == 0
    shared = initial._validate(path, base, tiny_benchmark/'44')
    bad = block('calculator.py', '<!-- invalid -->')
    model = FakeLLM([bad, BAD, bad, GOOD])
    prd = (tiny_benchmark/'44/vanilla_PRD.md').read_text()
    arm = generate.run_once(model, '44', prd, False, tmp_path/'arm', feedback_level=1,
                            paired=shared, max_repairs=2)
    assert arm['final_passed'] == 1 and arm['repairs_used'] == arm['response_retry_count'] == 2
    assert [r['rejection_occurrence'] for r in arm['rounds'] if r['response_status'] == 'format_error'] == [1, 1]
    assert 'changed' in model.prompts[-1].split('<ResponseFeedback>')[1]
    assert 'test_sum' not in model.prompts[-1]


@pytest.mark.parametrize('task, count, sample', [
    ('37', 5, 'lottery_system/services/list_manager'), ('44', 4, 'pathfinding'),
    ('29', 5, 'globalvar'), ('6', 2, 'analysis'), ('11', 1, 'utils'), ('18', 7, 'model/LU')])
def test_module_contract_covers_the_six_public_interfaces(task, count, sample):
    from provenance.loadability import public_module_paths
    paths = public_module_paths(BENCHMARKS[task]['interface'])
    assert len(paths) == count and f'src/{sample}' in paths
