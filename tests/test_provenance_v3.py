"""Level 3 should offer actionable evidence without publishing the test oracle."""
import json
import pytest

from provenance.evidence import build_evidence, render, request_evidence


PUBLIC = 'Top-level modules under src/:\nprice\n  fare(x)\nmodels\n  Edge(x)  # attrs: weight (= distance), line'
PRD = """## 2. Requirements
- Fare over 32 kilometers increases by 1 yuan per additional 10 kilometers, e.g., 32-52 kilometers: 7 yuan, 52-72 kilometers: 8 yuan.
- A graph stores directed connections.
## 3. Architecture
- A graph stores undirected connections.
## 4. Fare
- Fare over 32 kilometers increases by 1 yuan per additional 20 kilometers.
"""
SOURCE = """from .models import Edge
def fare(distance):
    return (distance - 32000) // 10000
"""
EDGE = 'class Edge:\n    def __init__(self, x): self.distance = x\n'
PRIVATE = 'hidden_oracle_418'
IMPORT = f'src/price.py:1: in <module>\nImportError: {PRIVATE}'
ATTR = f"AttributeError: 'Edge' object has no attribute 'weight' {PRIVATE}"


def sample(root, *, source=SOURCE, model=EDGE, interface=PUBLIC, prd=PRD, cases=None, revision=0):
    src = root / 'src'
    src.mkdir(exist_ok=True)
    (src / 'price.py').write_text(source)
    (src / 'models.py').write_text(model)
    selection = {'prd': prd, 'interface': interface}
    if cases is None:
        cases = [('fee', 'AssertionError', {'price.py': [3]}),
                 ('one', ATTR, {'models.py': [2]}), ('two', IMPORT, {}), ('three', IMPORT, {})]
    items = {m: {'status': 'fail', 'cases': [
        {'status': 'fail', 'message': error, 'node': PRIVATE, 'pg_lines': lines}]}
             for m, error, lines in cases}
    return root, root, selection, {'items': items, 'source_hash': str(revision)}, revision


def test_public_mismatches_group_by_impact_and_precede_other_evidence(tmp_path):
    graph = build_evidence(*sample(tmp_path))
    for size in (3, 1):
        text = render(graph, size)
        assert text.count('from .models import Edge') == 1
        assert 'L1' in text and 'relative import' in text and 'top-level' in text
        assert 'Edge.weight' in text and 'not found' in text and 'distance' in text
        assert text.index('two, three') < text.index('Edge.weight') < text.index('price.py::fare')
        assert 'Priority' in text and '2 metrics' in text
        for private in (PRIVATE, 'AttributeError', 'AssertionError', 'ImportError', 'Traceback'):
            assert private not in text


def test_priority_orders_shared_contracts_before_single_metric_contracts(tmp_path):
    args = sample(tmp_path, interface=PUBLIC+'\nother',
                  cases=[('a', 'src/other.py:1: ImportError', {}),
                         ('b', IMPORT, {}), ('c', IMPORT, {})])
    (tmp_path/'src/other.py').write_text('from .price import fare')
    text = render(build_evidence(*args), 3)
    assert text.index('from .models import Edge') < text.index('from .price import fare')


@pytest.mark.parametrize('code', [
    EDGE+'    @property\n    def weight(self): return self.distance\n',
    EDGE+'    weight: int\n', EDGE+'    def __getattr__(self, name): return 0\n',
    EDGE.replace('Edge:', 'Edge(Base):'), EDGE+'    def assign(self): setattr(self, "weight", 0)\n'])
def test_no_claim_for_dynamic_or_inherited_attribute(tmp_path, code):
    graph = build_evidence(*sample(tmp_path, model=code))
    assert 'Edge.weight' not in render(graph, 3)


def test_ignore_relative_import_in_a_real_package_and_private_attributes(tmp_path):
    args = sample(tmp_path, interface='pkg.models\n  Edge(x)  # attrs: distance\npkg.price\n  fare(x)',
                  cases=[('a','src/pkg/price.py:1: ImportError',{}),('b',ATTR,{'models.py':[2]})])
    (tmp_path/'src/pkg').mkdir()
    (tmp_path/'src/pkg/price.py').write_text(SOURCE)
    text = render(build_evidence(*args), 3)
    assert 'relative import' not in text and 'weight' not in text


def test_syntax_location_is_recomputed_from_public_code(tmp_path):
    graph = build_evidence(*sample(tmp_path, source='def broken(:\n    pass',
                                   cases=[('x', f'src/price.py:404: SyntaxError: {PRIVATE}', {})]))
    text = render(graph, 3)
    assert 'price.py' in text and 'L1' in text and '404' not in text and PRIVATE not in text


def test_examples_compare_both_rates_without_voting_or_counting_copies(tmp_path):
    first = PRD.splitlines()[1]
    doc = PRD + first + '\n- Another fare over 50 kilometers increases by 1 yuan per additional 50 kilometers.\n'
    graph = build_evidence(*sample(tmp_path, cases=[('fee', 'AssertionError', {'price.py':[3]})], prd=doc))
    text = render(graph, 3)
    assert 'example range' in text and 'supports b4' in text and 'against b1' in text
    assert text.count('example range') == 1 and '50 kilometers' not in text
    assert 'example range' not in render(graph, 1)
    assert 'correct choice' not in text


def test_distinct_context_for_each_side_with_no_cross_subject_votes(tmp_path):
    doc = """## 2. Rules
- A weighted directed graph serves the station network.
## 3. Design
- The station network is a weighted undirected graph.
- Station network links are bidirectional.
- The station network has unidirectional links.
- The storage replication protocol is bidirectional.
"""
    graph = build_evidence(*sample(tmp_path, source='def station_network_graph(): return 1',
                                   cases=[('path', 'AssertionError', {'price.py':[1]})], prd=doc))
    text = render(graph, 3)
    assert 'b3 supports b2' in text and 'b4 supports b1' in text
    assert 'storage replication' not in text


def test_ambiguous_example_intervals_do_not_produce_a_vote(tmp_path):
    doc = PRD.replace('52-72', '52-62')
    graph = build_evidence(*sample(tmp_path, cases=[('fare', 'AssertionError', {'price.py':[3]})], prd=doc))
    assert 'example range' not in render(graph, 3)


def test_repeated_implementation_evidence_is_local_and_excludes_retries(tmp_path):
    cache = {}
    def call(i, code=SOURCE, *, scope=cache):
        return request_evidence(scope, *sample(tmp_path, revision=i, source=code,
                                cases=[('fare', 'AssertionError', {'price.py':[3]})]))
    first, views, _ = call(0)
    assert 'Prior failed' not in views[3]
    retry, _, meta = call(0)
    assert not meta['built'] and first == retry
    second, views, meta = call(2, SOURCE+'# different revision\n')
    assert meta['repeated_items'] == meta['comparable_items'] == 1
    assert 'Prior failed' in views[3] and '10000' in views[3] and 'b1' in views[3]
    assert second['failing'][0]['history'][0]['rounds'] == [0]
    assert 'Prior failed' not in views[1]
    # A different rate is not a repeat, even with the same affected metric.
    _, changed, meta = call(3, SOURCE.replace('10000', '20000'))
    assert meta['comparable_items'] == 1 and meta['repeated_items'] == 0
    assert 'Prior failed' not in changed[3]
    assert 'previous choice' in changed[3] and '// 10000' in changed[3] and '// 20000' in changed[3]
    assert 'previous choice' not in changed[1]
    assert 'Prior failed' not in call(4, scope={})[1][3]
    assert 'Prior failed' not in call(0)[1][3]  # restored source, no stale candidate


def test_unchanged_contract_is_one_finding_even_if_it_blocks_several_metrics(tmp_path):
    cache = {}
    request_evidence(cache, *sample(tmp_path))
    _, views, meta = request_evidence(cache, *sample(tmp_path, revision=2))
    assert meta['interface_mismatches'] == 2  # one import, one attribute
    assert meta['repeated_items'] == 4
    assert 'Prior failed' in views[3]
    assert 'ImportError' not in views[3] and PRIVATE not in views[3]


def test_repeated_boundary_distinguishes_operators_and_failure_classes(tmp_path):
    cache = {}
    def call(i, op, error):
        code = f'def fare(distance):\n    if distance {op} 32000: return 6\n'
        return request_evidence(cache, *sample(tmp_path, source=code, revision=i,
                                cases=[('fare',error,{'price.py':[2]})]))
    call(0, '<', 'AssertionError')
    assert call(1, '<=', 'AssertionError')[2]['repeated_items'] == 0
    assert call(2, '<=', 'ValueError')[2]['repeated_items'] == 0
    _, views, meta = call(3, '<', 'AssertionError')
    assert meta['repeated_items'] == 1 and 'distance < 32000' in views[3]


def test_aggregates_count_evaluated_candidates_before_rollback_and_separate_retries(tiny_benchmark, tmp_path):
    from generate import run_once
    from test_provenance import benchmark, PRD as addition_prd
    from test_repair import FakeLLM, BAD, GOOD, code
    from repair import evaluation
    benchmark(tiny_benchmark)
    run = tmp_path / 'trial'
    model = FakeLLM([code('4'), BAD, '', code('4'), GOOD])
    state = run_once(model, '44', addition_prd, False, run, feedback_level=3, max_repairs=3)
    assert state['kg_regression_rate'] == .5  # one regression in two prior passes across changes
    assert state['kg_item_repair_rate'] == .5
    assert state['kg_evidence_coverage'] == 1
    assert state['kg_evidence_change_rate'] == 1 and state['kg_guided_evaluations'] == 2
    assert state['kg_test_commands'] == 6 and state['kg_blocked_test_rate'] == 0
    assert state['kg_blocker_resolution_rate'] is None
    assert state['kg_repeated_failure_rate'] is None  # same active evaluation throughout
    assert state['kg_interface_mismatch_count'] == 0
    assert 'kg_regression_rate' in evaluation.SUMMARY_FIELDS
    assert json.loads((run / 'result.json').read_text())['kg_regression_rate'] == .5


def test_blockage_is_measured_even_when_no_requirement_can_be_linked(tiny_benchmark, tmp_path):
    from generate import run_once
    from test_repair import FakeLLM, BAD, GOOD
    bad = BAD.replace('def add', 'import nonexistent_missing_module\ndef add')
    state = run_once(FakeLLM([bad, BAD, GOOD]), '44', '## 2. Rules\n- Add integers',
                     False, tmp_path / 'trial', feedback_level=3, max_repairs=2)
    assert state['kg_blocked_test_rate'] == pytest.approx(1/3)
    assert state['kg_blocker_resolution_rate'] == 1  # the formerly blocked command runs, but fails
    assert state['kg_item_repair_rate'] == .5
    assert state['kg_evidence_coverage'] == .5 and state['kg_guided_evaluations'] == 1
    assert state['kg_regression_rate'] is None


def test_filtered_files_do_not_count_as_delivered_evidence():
    from provenance import evidence
    pg = {'failing':[{'metric':'a','interface_links':[], 'linked_items':[
        {'via':'one.py::fn'}, {'via':'two.py::fn'}], 'coverage': [], 'static': []},
        {'metric':'b','interface_links':[{'file':'contract.py'}],'linked_items':[]},
        {'metric':'c','interface_links':[],'linked_items':[]}]}
    assert evidence.exposure(pg, 0) == (0, [])
    assert evidence.exposure(pg, 1) == (2, ['src/contract.py', 'src/one.py'])


def test_standard_dataclass_fields_are_checked_but_other_decorators_remain_uncertain(tmp_path):
    edge = 'from dataclasses import dataclass\n@dataclass(frozen=True)\nclass Edge:\n    distance: int\n    line: str\n'
    def text(source):
        return render(build_evidence(*sample(tmp_path, model=source,
                                            cases=[('m', ATTR, {'models.py':[3, 4]})])), 3)
    assert 'Edge.weight' in text(edge)
    assert 'Edge.weight' not in text(edge+'    weight: int\n')
    assert 'Edge.weight' not in text(edge.replace('@dataclass', '@custom'))


def test_rate_history_prefers_divisor_over_bypassed_thresholds(tmp_path):
    cache = {}
    def call(index, divisor):
        code = ('def fare(distance):\n    if distance <= 32000: return 3\n'
                f'    return (distance-32000) // {divisor}\n')
        return request_evidence(cache, *sample(tmp_path, revision=index, source=code,
                                     cases=[('a', 'AssertionError', {'price.py':[2, 3]})]))
    call(0,10000)
    _, views, meta = call(1,10000)
    assert '10000 ↔ b1' in views[3] and 'distance <= 32000' not in views[3]
    assert call(2,20000)[2]['repeated_items'] == 0
