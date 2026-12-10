import json
from pathlib import Path
from kg.extract import extract_structure
from kg.graph import build_graph, write_graph
from kg.sources import index_prd


def fixture_structure(tmp_path, test_body=None):
    code = tmp_path / 'src'
    tests = tmp_path / 'evaluation'
    code.mkdir()
    tests.mkdir()
    (code / 'fare.py').write_text('def tier(x):\n    return x\n\ndef Sum_money(x):\n    return tier(x)\n\nclass Meter:\n    def read(self):\n        return Sum_money(1)\n')
    (tests / 'test_fare.py').write_text(test_body or
        'from fare import Sum_money as calculate_fare, Meter\n'
        'def test_fare():\n    meter = Meter()\n    assert calculate_fare(1234567) == "SECRET_ORACLE"\n    meter.read()\n')
    structure = extract_structure(code, tests, {'1': ['pytest evaluation/test_fare.py::test_fare']})
    return structure


def test_alias_and_transitive_calls(tmp_path):
    s = fixture_structure(tmp_path)
    assert {'fare.Sum_money', 'fare.Meter', 'fare.Meter.read'} <= set(s.metrics['1']['targets'])
    assert ('fare.Sum_money', 'fare.tier') in s.calls
    assert s.metrics['1']['resolved']


def test_extraction_does_not_import_code(tmp_path):
    marker = tmp_path / 'executed'
    s = fixture_structure(tmp_path)
    path = tmp_path / 'src/fare.py'
    path.write_text(f'from pathlib import Path\nPath({str(marker)!r}).touch()\n' + path.read_text())
    extract_structure(path.parent, tmp_path / 'evaluation', {'1': ['pytest evaluation/test_fare.py']})
    assert not marker.exists()


def test_test_literals_and_assertions_not_in_projection(tmp_path):
    s = fixture_structure(tmp_path)
    projection = json.dumps(s.model_projection())
    assert 'SECRET_ORACLE' not in projection
    assert '1234567' not in projection
    assert 'test_fare' not in projection


def test_dynamic_calls_remain_unresolved(tmp_path):
    s = fixture_structure(tmp_path, 'import fare\ndef test_fare():\n    getattr(fare, "Sum_money")(1)\n')
    assert not s.metrics['1']['resolved']
    assert s.unresolved


def test_graph_round_trip_preserves_edge_evidence(tmp_path):
    s = fixture_structure(tmp_path)
    d = index_prd('Calculate fare.', revision_id=0)
    rid = next(iter(d.items))
    link = {'kind': 'implements', 'requirement_id': rid, 'symbol_id': 'fare.Sum_money',
            'concept': 'fare', 'prd_quote': 'Calculate fare.', 'code_quote': 'return tier(x)'}
    graph = build_graph(d, s, '', [link])
    path = tmp_path / 'graph.json'
    write_graph(graph, path)
    value = json.loads(path.read_text())
    assert value['kg_schema_version'] == 1
    assert any(e['method'] == 'llm_inferred' for e in value['edges'])
    assert all('relation' in e and 'anchors' in e for e in value['edges'])
