"""The model receives L2 inputs plus a projection of code/PRD paths only."""
import json
import re

import pytest

from provenance.prd import parse_items
from provenance.relations import expand, relation
from test_provenance_v3 import sample, PRIVATE


def test_l3_differs_only_by_retrieved_paths_even_after_rollback_and_retry(tiny_benchmark, tmp_path):
    from generate import run_once
    from test_provenance import benchmark, PRD
    from test_repair import FakeLLM, GOOD, code
    benchmark(tiny_benchmark)
    prompts = {}
    for level in (1, 2, 3):
        model = FakeLLM([code('4'), code('a-b'), '', code('4 # still 4'), GOOD])
        state = run_once(model, '44', PRD, False, tmp_path/str(level),
                         feedback_level=level, max_repairs=3)
        assert state['status'] == 'passed' and state['repairs_used'] == 3
        assert state['rollback_count'] == 1 and state['response_retry_count'] == 1
        assert state['evaluation_count'] == 4
        prompts[level] = model.prompts
    assert prompts[1][0] == prompts[2][0] == prompts[3][0]
    for level in (1, 2, 3):
        text = prompts[level][-1].partition('<CodeDiagnostics>')[2].partition('</CodeDiagnostics>')[0]
        assert 'same Python AST' in text and 'return a - b' in text and '1/2 → 0/2' in text
        assert ('6.2' in text) == (level != 1)
        assert 'test_hidden' not in text and 'AssertionError' not in text
    assert all('6.1' not in p and '6.2' not in p and '<Provenance>' not in p for p in prompts[1])
    for plain, augmented in zip(prompts[2][1:], prompts[3][1:], strict=True):
        text = augmented.partition('<Provenance>')[2].partition('</Provenance>')[0]
        assert 'calculator.py::add' in text and 'Add integers' in text
        assert re.sub(r'\n\n<Provenance>.*?</Provenance>', '', augmented, flags=re.S) == plain
        assert not any(word in text for word in (
            'Priority', 'Check ', 'Review first', 'Request ', 'unchanged', 'lost ', 'Preserve ',
            'same Python AST', 'return a - b', 'test_hidden', 'AssertionError'))
    assert all('kg_effect' not in r or 'edit_examples' not in r['kg_effect'] for r in state['rounds'])
    assert json.loads((tmp_path/'3/rounds/001/kg.json').read_text())['projection'] == 'paths_only'


def test_blocked_code_with_public_interface_gets_exactly_l2_when_no_path(tmp_path):
    from context import build_prompt
    from provenance.retrieval import request_evidence, exposure
    args = sample(tmp_path, cases=[('x', 'src/price.py:1: in <module>\nImportError: ' + PRIVATE, {})])
    graph, views, metrics = request_evidence({}, *args)
    assert views == {} and exposure(graph, 3) == (0, [])
    assert metrics['linked_items'] == 0
    assert not graph['failing'][0].get('interface_links')
    fixed, validation = args[2:4]
    assert build_prompt(fixed, {}, validation, [], feedback_level=2) == build_prompt(
        fixed, {}, validation, [], feedback_level=3, kg_text=next(iter(views.values()), ''))


def test_retrieval_has_no_independent_diagnostics_or_prior_attempts(tmp_path, monkeypatch):
    from provenance import evidence
    from provenance.retrieval import request_evidence, render
    def forbidden(*args, **kwargs):
        pytest.fail("Independent diagnostic invoked during path retrieval")
    for key in ('Loadability', 'interface_links', 'inspect', 'candidates', 'attach_history',
                'repair_focus', 'history_lines', 'review_lines', 'set_streaks'):
        monkeypatch.setattr(evidence, key, forbidden)
    graph, views, _ = request_evidence({}, *sample(tmp_path))
    assert 'price.py::fare' in views[3] and 'additional 20 kilometers' in views[3]
    for block in graph['failing']:
        block.update(reviews=[{'detail': PRIVATE}], possible_gaps=[PRIVATE], history=[PRIVATE],
                     interface_links=[{'findings': [PRIVATE]}], categories=[PRIVATE])
    graph['review_items'] = [PRIVATE]
    for limit, prompt in views.items():
        assert render(graph, limit) == prompt
        assert not any(token in prompt for token in (PRIVATE, 'ImportError', 'AttributeError',
                       'Interface', 'supports b', 'Priority', 'should', 'alternative', 'Ochiai'))


def test_supplement_a_local_exception_without_turning_unrelated_negation_into_conflict():
    items = parse_items("""## 2. Rules
### 2.1 Dashboard
- Display the parcel courier and parcel status.
### 2.4 Assignment
- When the parcel courier is "Alice", do not filter the previous winners.
- Fallback rule if the courier is "Bob" and the parcel is late, call support.
### 2.5 Audit
- Archive delivery reports.
- Do not archive delivery reports.
- Do not archive delivery reports for "Bob".
""")
    dashboard, special, fallback, yes, no, qualified = items
    assert relation(special, dashboard) != 'opposing terms'
    assert relation(yes, no) == 'opposing terms'
    assert relation(yes, qualified) != 'opposing terms'
    pairs, extras = expand([special.idx], items, {i.idx: i for i in items}, limit=1)
    assert pairs == [{'a': special.idx, 'b': fallback.idx, 'relation': 'related rule'}]
    assert [i['item'] for i in extras] == [fallback.idx]


@pytest.mark.parametrize('caller,helper_hit,expect', [
    ('self._reserve_parcel(self.eligible(rows))', False, True),
    ('self._reserve_parcel(self.eligible(rows))', True, False),
    ('other._reserve_parcel(self.eligible(rows))', False, False),
])
def test_unobserved_sibling_is_a_static_hint_not_a_coverage_edge(tmp_path, caller, helper_hit, expect):
    src = f"""class Store:
    def eligible(self, rows): return rows
    def _reserve_parcel(self, rows): return rows[:1]
    def run(self, rows): return {caller}
class Unrelated:
    def _reserve_parcel(self, rows): return rows
"""
    prd = '## 2. Selection\n- Select eligible rows.\n- Reserve parcel when the queue is full.'
    args = sample(tmp_path, source=src, interface='price.Store()\n  eligible(rows)', prd=prd,
                  cases=[('x', 'AssertionError', {'price.py': [2, 3] if helper_hit else [2]})])
    from provenance.retrieval import request_evidence, render
    graph, _, _ = request_evidence({}, *args)
    block = graph['failing'][0]
    helper = 'price.py::Store._reserve_parcel'
    assert (helper in block['coverage']) == helper_hit
    assert bool(block.get('static_helpers')) == expect
    assert 'static call' not in render(graph, 1)
    if expect:
        text = render(graph, 3)
        assert 'static call' in text and 'not observed' in text
        assert 'Store.run' in text and helper in text and 'Reserve parcel' in text
        assert 'Unrelated' not in text and PRIVATE not in text
        assert all(link['via'] != helper for link in block['linked_items'])


@pytest.mark.parametrize('failure', [
    "TypeError: 'module' object is not callable",
    "TypeError: isinstance() arg 2 must be a type, a tuple of types, or a union",
])
def test_common_diagnostics_public_class_shadowed_by_module(tmp_path, failure):
    from diagnostics import code_issues, issue_text
    call = 'Ticket(877)' if 'callable' in failure else 'isinstance(row, Ticket)'
    msg = f'evaluation/{PRIVATE}.py:88: in {PRIVATE}\n  assert records\n>  {call}\nE    {failure}'
    _, _, fixed, val, _ = sample(tmp_path, interface='app.data\n  Ticket(number)', cases=[
        ('METRIC_A',msg,{}), ('METRIC_B',msg,{}), ('METRIC_C',msg.replace("Ticket", "Unknown"),{})])
    data = tmp_path/'src/app/data'
    data.mkdir(parents=True)
    (data/'Ticket.py').write_text("class Ticket:\n    def __init__(self, number): self.number = number\n")
    init = data/'__init__.py'
    init.write_text('')
    issues = code_issues(tmp_path/'src', fixed, val)
    assert len(issues)==1 and issues[0]['kind']=='callable_export'
    for level in (1,2,3):
        text = issue_text(issues, level)
        assert 'app/data/__init__.py' in text and 'app/data/Ticket.py' in text
        assert ('METRIC_A' in text) == (level > 1)
        assert 'METRIC_C' not in text and PRIVATE not in text and '877' not in text and 'TypeError' not in text
    assert issue_text(issues, 2) == issue_text(issues, 3)
    for body in ['from .Ticket import Ticket', 'def __getattr__(name): return None']:
        init.write_text(body)
        assert not code_issues(tmp_path/'src', fixed, val)


def test_name_lookup_uses_generated_expression_and_public_interface_only(tmp_path):
    from diagnostics import code_issues, issue_text
    msg = (f'ERROR collecting evaluation/{PRIVATE}.py\nsrc/price.py:2: in Fee\n'
           f"E   NameError: name 'Ticket' is not defined\n{PRIVATE}")
    _, _, fixed, val, _ = sample(tmp_path, source='class Fee:\n    ticket: Ticket\n',
        interface='models\n  Ticket(number)\nprice\n  Fee()',
        cases=[('M1',msg,{}),('M2',msg.replace('Ticket', PRIVATE),{})])
    text = issue_text(code_issues(tmp_path/'src', fixed, val), 1)
    assert 'price.py L2' in text and 'Ticket' in text and 'models' in text
    assert 'binding' in text and 'NameError' not in text and PRIVATE not in text and 'M1' not in text
    for body in ["from models import Ticket\nclass Fee: ticket: Ticket",
                 "from __future__ import annotations\nclass Fee: ticket: Ticket"]:
        (tmp_path/'src/price.py').write_text(body)
        assert not code_issues(tmp_path/'src', fixed, val)


def test_public_method_mismatch_never_quotes_missing_private_methods(tmp_path):
    from diagnostics import code_issues, issue_text
    src = 'class Store:\n    def fetch_data(self): return 5\n'
    msg = "AttributeError: 'Store' object has no attribute 'fetch_path'"
    _, _, fixed, val, _ = sample(tmp_path, source=src, interface='price.Store()\n  fetch_path()',
                  cases=[('x',msg,{}),('y',msg.replace('fetch_path',PRIVATE),{})])
    text = issue_text(code_issues(tmp_path/'src', fixed, val), 2)
    assert 'Store.fetch_path' in text and 'price.py' in text and PRIVATE not in text
    (tmp_path/'src/price.py').write_text(src.replace('Store:', 'Store(Base):'))
    assert not code_issues(tmp_path/'src', fixed, val)


def test_repeat_detects_changed_function_even_if_module_differs(tmp_path):
    from diagnostics import Edits
    edits = Edits()
    def observe(number, body, parent):
        (tmp_path/'main.py').write_text(body)
        return edits.observe(number, tmp_path, parent)
    observe(0, "def fee(x): return x", None)
    observe(1, "def fee(x): return x <= 1\nflag=1", 0)
    change = observe(3, "def fee(x): return x<=1\nflag=2", 0)
    assert change['repeated_functions'] == {'main.py::fee':1}
    assert change['ast_repeat_of_round'] is None
    assert 'x <= 1' in change['examples'][0]['after']
    assert not observe(4, "def broken(", 0)['ast_comparable']
    assert observe(5, "def fee(x): return x # comment", 3)['ast_repeat_of_round'] == 0
    assert Edits().observe(0, tmp_path, None)['ast_repeat_of_round'] is None


def test_only_levels_with_item_results_see_a_regression_on_a_tie():
    from diagnostics import edit_text
    prior = dict(round=2, counts_as_repair=True, response_status='complete', total=6, passed=4,
                 edit_effect=dict(before_passed=4, examples=[]),
                 item_changes={'regressed':['LOST_A'], 'improved':['FIXED_B']})
    assert not edit_text([prior], 1)
    shared = edit_text([prior], 2, offset=2)
    assert 'Request 4' in shared and 'LOST_A' in shared and shared == edit_text([prior], 3, offset=2)
    prior.update(passed=3, rollback_to_round=0)
    assert '4/6 → 3/6' in edit_text([prior], 1) and 'LOST_A' not in edit_text([prior], 1)


def test_context_limits_drop_kg_then_diagnostics_and_preserve_current_code():
    from context import fit_prompt
    from test_feedback import FIXED, VALIDATION, HISTORY
    fixed = dict(FIXED, code_diagnostics="COMMON")
    def pack(level, disallow):
        def preflight(text):
            too_big = any(s in text for s in disallow)
            return {'tokens': 50000 if too_big else 500, 'runtime': {'context_length':32768}}
        return fit_prompt(fixed, {'src/fee.py':'CURRENT'}, VALIDATION, HISTORY, preflight=preflight,
                          feedback_level=level, kg_views={3:'GRAPH'})
    for oversized in (['GRAPH'], ['COMMON']):
        left, right = (pack(level, oversized) for level in (2, 3))
        assert left['prompt'] == right['prompt'] and 'CURRENT' in right['prompt']
        assert ('COMMON' in right['prompt']) == ('COMMON' not in oversized)
    for level in (0, 4):
        assert 'COMMON' not in pack(level, [])['prompt']


def test_supplement_local_shared_subjects_with_distinct_actions_as_context_only():
    items = parse_items("""## 2. Library
### 2.1 Import
- Read the library index from space-separated text files.
- Store a backup of the library index in comma-separated format after each import.
- Suitable for business applications that use audio recordings in a school.
- Suitable for business transactions during the validation process for vendors.
### 2.2 Review
- Save the library index in a separated audit folder.
""")
    left, right, other, unrelated, elsewhere = items
    assert relation(left, right) == 'related rule'
    assert relation(other, unrelated) is None
    pairs, _ = expand([left.idx], items, {x.idx: x for x in items}, compare=False)
    assert pairs == [dict(a=left.idx, b=right.idx, relation='related rule')]
    assert all(p['b'] != elsewhere.idx for p in pairs)
