"""Public-only load checks, spectrum ranking, gap candidates and repair guidance."""
import pytest

from provenance.evidence import build_evidence, render, request_evidence
from provenance.review import repair_focus
from test_provenance_v3 import sample, PRIVATE, IMPORT


@pytest.mark.parametrize('markup,label', [('<![CDATA[', 'CDATA'), ('<source code lang="python">', 'source tag'),
                                           ('<content>', 'content tag'), ('```python', 'Markdown fence')])
def test_repeated_wrappers_are_detected_without_modifying_sources(tmp_path, markup, label):
    code = markup + '\nx = 1'
    args = sample(tmp_path, source=code, model=code, cases=[
        ('a', 'src/price.py:88: SyntaxError: '+PRIVATE, {})])
    graph, views, meta = request_evidence({}, *args)
    assert label in views[1] and '2 generated files' in views[1] and 'models.py' in views[1]
    assert PRIVATE not in views[3] and '88' not in views[3]
    assert (tmp_path/'src/price.py').read_text() == code
    assert meta['interface_items'] == 1 and graph['failing'][0]['linked_items'] == []


def test_compiles_without_execution_and_recomputes_line(tmp_path):
    path = tmp_path/'should_not_exist'
    args = sample(tmp_path, source=f'open({str(path)!r},"w")\nfrom __future__ import annotations',
                  cases=[('a', 'src/price.py:1: SyntaxError', {})])
    text = render(build_evidence(*args), 3)
    assert 'future imports' in text and 'L2' in text and not path.exists()


def test_package_level_and_circular_imports_are_distinct(tmp_path):
    args = sample(tmp_path, source='def fare(x): pass',
                  cases=[('a', 'src/price/__init__.py:1: ImportError '+PRIVATE, {})])
    (tmp_path/'src/price').mkdir()
    (tmp_path/'src/price/__init__.py').write_text('from ..models import Edge')
    text = render(build_evidence(*args), 3)
    assert 'beyond' in text and 'same import name' in text and PRIVATE not in text
    (tmp_path/'src/price/__init__.py').unlink()
    args = sample(tmp_path, source='from models import Edge', model='from price import fare',
                  cases=[('a', IMPORT, {})])
    text = render(build_evidence(*args), 3)
    assert 'price → models → price' in text and 'No direct declaration' in text
    assert PRIVATE not in text and 'ImportError' not in text
    args = sample(tmp_path, source='def __getattr__(name): pass\ndef load(): import models',
                  model='from price import fare', cases=[('a', IMPORT, {})])
    text = render(build_evidence(*args), 3)
    assert 'No direct declaration' not in text and 'cycle' not in text


def test_deduplicated_spectra_and_local_dependencies(tmp_path):
    code = 'def fare(distance):\n    km = distance / 1000\n    fee = km / 20\n    return fee\n'
    trace = {'price.py': [2, 3, 4]}
    args = sample(tmp_path, source=code, cases=[('f1', 'AssertionError', trace), ('f2', 'AssertionError', trace)])
    args[3]['items']['ok'] = {'status': 'pass', 'cases': [
        {'node': 'hidden_passing_node', 'status': 'pass', 'pg_lines': {'price.py': [2]}}]}
    graph = build_evidence(*args)
    spec = graph['coverage_spectrum']
    assert (spec['failed'], spec['passed']) == (1, 1)
    stats = spec['functions']['price.py::fare']
    assert stats['ochiai'] == pytest.approx(.70711) and stats['lines'][4]['ochiai'] == 1
    assert 'L2 → L3 → L4' in render(graph, 3)
    assert 'hidden_passing_node' not in render(graph, 3) and PRIVATE not in render(graph, 3)
    assert 'Ochiai' not in render(graph, 1)


def test_uncovered_assignment_omitted_from_possible_flow(tmp_path):
    source = 'def fare(distance):\n    part = distance * 2\n    return part'
    args = sample(tmp_path, source=source, cases=[('a', 'AssertionError', {'price.py':[3]})])
    assert 'possible dependency' not in render(build_evidence(*args), 3)


def test_missing_initial_field_is_a_hypothesis_not_a_value(tmp_path):
    source = 'class Parcel:\n    def __init__(self):\n        self.weight = 91329'
    prd = '## 2. Parcel\n- Initial Parcel attributes: name.\n- Core attributes: `name`, `weight`.'
    args = sample(tmp_path, source=source, interface='price\n  Parcel()', prd=prd,
                  cases=[('f', 'AssertionError: '+PRIVATE, {'price.py':[3]})])
    graph = build_evidence(*args)
    text = render(graph, 3)
    assert 'Possible specification gap' in text and 'Parcel.weight' in text
    assert PRIVATE not in text and '91329' not in text and 'Do not invent' in text
    args[2]['prd'] = prd.replace('name.', 'name, weight = 10.')
    assert not build_evidence(*args)['failing'][0]['possible_gaps']


def test_range_gap_is_grounded_in_another_visible_interval(tmp_path):
    prd = ('## 2. Fare\n- Progressive tier: 5-8 kilometers (4 yuan)\n'
           '## 4. Data\n- Fare for 0-5 kilometers is 3 yuan')
    args = sample(tmp_path, source='def fare(distance): return distance / 1000', prd=prd,
                  cases=[('f', 'AssertionError', {'price.py':[1]})])
    graph = build_evidence(*args)
    assert graph['failing'][0]['possible_gaps'][0]['refs'] == [1, 2]
    assert '0-5 kilometers' in render(graph, 3)
    args[2]['prd'] = prd.split('## 4')[0]
    assert not build_evidence(*args)['failing'][0]['possible_gaps']


def test_focus_counts_charged_edits_only_and_calls_out_rolled_back_change():
    graph = {'failing': [{'metric':'a', 'linked_items':[{'via':'a.py::f'}]}]}
    records = [dict(counts_as_repair=True, round=1, rollback_to_round=0,
                    kg_effect=dict(regressed=['b'], functions=['a.py::f'], changed_functions=[],
                                   changed_passing_functions=['b.py::g'])),
               dict(counts_as_repair=False, round=2, response_status='format_error')]
    lines = ' '.join(repair_focus(graph, records, offset=2, max_repairs=2))
    assert 'Request 3 was rolled back' in lines and 'b.py::g' in lines and 'a.py::f' in lines
    assert 'Last repair step' in lines
    assert 'Last repair step' not in ' '.join(repair_focus(graph, records, max_repairs=3))


def test_calculation_gap_checks_the_rest_of_the_selected_document(tmp_path):
    args = sample(tmp_path, source='def calculate_estimated_time(distance): return distance/20',
                  prd='## 2. Display\n- Estimated travel time',
                  cases=[('f', 'AssertionError', {'price.py':[1]})])
    gap = build_evidence(*args)['failing'][0]['possible_gaps'][0]
    assert gap['kind'] == 'calculation' and gap['refs'] == [1]
    args[2]['prd'] += '\n## 4. Rules\n- Estimated travel time is 2 minutes per kilometer.'
    assert not build_evidence(*args)['failing'][0]['possible_gaps']
