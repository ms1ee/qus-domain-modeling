"""Grounded L3 feedback should lead with executed operations, not incidental classes."""
from provenance.evidence import build_evidence, render, exposure
from provenance.review import compare_revision
from test_provenance_v3 import sample, PRIVATE


SOURCE = """class Parcel:
    def __init__(self, name): self.name = name
def _unused_export(rows): return rows
def export_to_csv(rows):
    return list(rows)
"""
PRD = """## 2. Features
- Show a banner whenever a parcel changes destination.
- Print notifications about parcel delivery and arrival.
- Display a parcel history with arrival dates.
- Export the full collection of records to CSV.
## 4. Rules
- Never display a banner about parcel delivery or arrival dates.
"""
INTERFACE = 'price\n  Parcel(name)\n  export_to_csv(rows) -> list'


def export_graph(root, prd=PRD, interface=INTERFACE, lines=(2, 5)):
    return build_evidence(*sample(root, source=SOURCE, interface=interface, prd=prd,
                          cases=[('export', 'AssertionError: '+PRIVATE, {'price.py': lines})]))


def test_constructor_class_name_cannot_bury_executed_export(tmp_path):
    graph = export_graph(tmp_path)
    block = graph['failing'][0]
    assert block['linked_items'][0]['via'] == 'price.py::export_to_csv'
    assert block['linked_items'][0]['item'] == 4
    assert block['entrypoints'] == {'price.py::export_to_csv': [5]}
    for size in (1, 3):
        text = render(graph, size)
        assert 'price.py::export_to_csv L5' in text
        assert '_unused_export' not in text and PRIVATE not in text


def test_export_schema_gap_needs_visible_rule_and_observation(tmp_path):
    graph = export_graph(tmp_path)
    gap, = graph['failing'][0]['possible_gaps']
    assert gap['kind'] == 'csv_schema' and gap['refs'] == [4]
    assert 'CSV' in render(graph, 3) and 'Do not invent' in render(graph, 3)
    for args in [dict(lines=[2]), dict(prd=PRD.replace('CSV.', 'CSV (Date, Amount).')),
                 dict(prd=PRD + '\n- CSV columns are Date and Amount.'),
                 dict(interface=INTERFACE + ' # CSV header: Date,Amount'),
                 dict(prd=PRD.replace('Export', 'Import'))]:
        assert not export_graph(tmp_path, **args)['failing'][0]['possible_gaps']


def test_unlinked_executed_public_method_and_unchanged_operations(tmp_path):
    interface = 'price.Exporter()\n  emit(rows)\nother\n  transform(rows)'
    source = ('class Exporter:\n    def emit(self, rows): return transform(rows)\n'
              'def transform(rows): return rows\n')
    args = sample(tmp_path, source=source, interface=interface, prd='## 2. Features\n- Payment.',
                  cases=[('x', 'AssertionError', {'price.py':[2, 3]})])
    graph = build_evidence(*args)
    block, = graph['failing']
    assert not block['linked_items']
    assert block['entrypoints'] == {'price.py::Exporter.emit':[2]}
    assert exposure(graph, 3) == (1, ['src/price.py'])
    (tmp_path/'src/price.py').write_text(source.replace('return rows', 'return rows[:]'))
    _, effect = compare_revision(graph, 3, tmp_path/'src', interface)
    assert 'price.py::Exporter.emit' in effect['functions']
    effect['persistent'] = ['x']
    records = [dict(round=1, counts_as_repair=True, kg_effect=effect)]
    text = render(graph, 3, records=records)
    assert 'unchanged interface path' in text and 'price.py::Exporter.emit L2' in text
    assert 'price.py::transform L3' not in text and PRIVATE not in text
    effect['changed_functions'].append('price.py::Exporter.emit')
    assert 'unchanged interface path' not in render(graph, 3, records=records)


def test_secondary_evidence_expands_after_repeated_failure_only(tmp_path):
    graph = export_graph(tmp_path)
    block = graph['failing'][0]
    block['linked_items'] = [dict(block['linked_items'][0], item=i, text=f'clause-{i}')
                             for i in range(1, 6)]
    block.update(supplements=[], conflict_pairs=[], related_pairs=[], possible_gaps=[])
    records = [dict(round=i, counts_as_repair=True, kg_effect={'persistent':['export']})
               for i in range(1, 4)]
    retry = dict(round=2, counts_as_repair=False, response_status='format_error')
    assert 'clause-4' not in render(graph, 3, records=[records[0], retry])
    assert 'clause-4' in render(graph, 3, records=records[:2])
    assert 'clause-5' not in render(graph, 3, records=records[:2])
    assert 'clause-5' in render(graph, 3, records=records)
    assert 'clause-5' not in render(graph, 1, records=records)
    assert 'clause-4' not in render(graph, 3, records=records + [
        dict(round=4, counts_as_repair=True, kg_effect={'persistent':[]})])
