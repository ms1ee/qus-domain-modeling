"""Use small independent contracts, with no model or benchmark answers available to the graph."""
from provenance.evidence import build_evidence, feedback_views, render


PRD = """## 1. Overview
- Distances are measured in meters.
## 2. Functions
### 2.1 Fare
- Fare boundary at 6000 meters costs 3 yuan.
- Extended fare over 32 kilometers increases by 1 yuan per additional 10 kilometers.
- Regular fare for 0-6 kilometers is 3 yuan.
- Regular fare for 6-12 kilometers is 4 yuan.
- Network graph uses directed edges.
## 4. Data
### 4.2 Fare rules
- Extended fare over 32 kilometers increases by 1 yuan per additional 20 kilometers.
- Network graph uses undirected edges.
- Warehouse inventory is 10 units.
"""
SOURCE = """def fare(distance):
    if distance <= 6000:
        return 3
    extra_distance = distance - 32000
    return 6 + extra_distance // 10000
"""


def evidence(root, source, cases, *, prd=PRD, interface=''):
    src = root / 'src'
    src.mkdir(exist_ok=True)
    (src / 'price.py').write_text(source)
    items = {}
    for metric, (lines, error) in enumerate(cases, 1):
        case = {'node': 'test_secret', 'status': 'fail', 'message': error,
                'pg_lines': {'price.py': lines} if lines else {}}
        items[str(metric)] = {'status': 'fail', 'cases': [case]}
    return build_evidence(root, root, {'prd': prd, 'interface': interface},
                          {'source_hash': 'fixture', 'items': items}, 0)


def test_executed_conditions_distinguish_two_metrics_on_one_function(tmp_path):
    pg = evidence(tmp_path, SOURCE, [([2, 3], 'AssertionError'), ([2, 4, 5], 'AssertionError')])
    boundary, extended = pg['failing']
    assert boundary['linked_items'][0]['item'] == 1
    assert extended['linked_items'][0]['item'] == 2
    text = feedback_views(pg)[3]
    assert '4.2' in text and 'additional 20 kilometers' in text and 'additional 10 kilometers' in text
    assert 'Warehouse' not in text and 'AssertionError' not in text
    assert 'price.py::fare' in text and 'L2' in text and 'L5' in text
    assert 'additional 20 kilometers' not in render(pg, 1)


def test_neighbouring_fares_are_not_conflicts_and_distinct_rules_are(tmp_path):
    pg = evidence(tmp_path, SOURCE, [([2, 3], '')], prd="""## 2. Fare
- Fare for 0-6 kilometers is 3 yuan.
- Fare for 6-12 kilometers is 4 yuan.
## 4. Fare
- Fare for 0-6000 meters is 3 yuan.
- Fare for 0-5 kilometers is 3 yuan.
""")
    pairs = pg['failing'][0]['conflict_pairs']
    assert pairs and not any({p['a'], p['b']} == {1, 2} for p in pairs)
    assert '0-5 kilometers' in render(pg, 3)
    assert all({p['a'], p['b']} != {1, 3} for p in pairs)


def test_opposing_directions_without_numbers_and_deduplicated_paths(tmp_path):
    pg = evidence(tmp_path, 'def network_graph_edges(): return "directed"\n',
                  [([1], 'AssertionError')] * 3)
    text = render(pg, 3)
    assert 'directed edges' in text and 'undirected edges' in text and 'conflict' in text.lower()
    assert '1, 2, 3' in text and text.count('price.py::network_graph_edges') == 1
    assert all(l['section'].startswith('2') for l in pg['failing'][0]['linked_items'])


def test_collection_failure_uses_only_public_import_contract(tmp_path):
    message = ('evaluation/tests/test_secret.py:5: in <module>\nsrc/price.py:1: in <module>\n'
               'E ImportError: private_expectation')
    pg = evidence(tmp_path, 'from .models import Edge\ndef fare(): return 3\n', [([], message)],
                  interface='Top-level modules under src/:\nmodels\n  Edge(x)\nprice\n  fare()\n')
    text = render(pg, 3)
    assert 'price.py' in text and 'models' in text and 'Top-level modules' in text
    assert pg['failing'][0]['linked_items'] == []
    assert not any(word in text for word in ('ImportError', 'test_secret', 'private_expectation', 'yuan'))


def test_missing_attribute_selects_declared_symbol_without_disclosing_error(tmp_path):
    pg = evidence(tmp_path, 'class Edge:\n    def __init__(self,x): self.distance=x\n',
                  [([2], "E AttributeError: 'Edge' object has no attribute 'weight' secret_marker")],
                  interface='price\n  Edge(x)  # attrs: weight (= distance), line\n  secret_other()\n')
    text = render(pg, 3)
    assert 'Edge(x)' in text and 'weight (= distance)' in text and 'price.py' in text
    assert 'AttributeError' not in text and 'secret' not in text and 'yuan' not in text


def test_coverage_traces_drive_token_delta_with_identical_history():
    from context import fit_prompt
    from test_feedback import FIXED, VALIDATION, HISTORY
    packed = fit_prompt(FIXED, {}, VALIDATION, HISTORY, feedback_level=3, kg_views={3: 'evidence'},
                        preflight=lambda p: {'tokens': len(p), 'runtime': {'context_length': 32768}})
    assert packed['kg_input_tokens'] == len('<Provenance>\nevidence\n</Provenance>\n\n')



def test_checked_but_untaken_intervals_do_not_hide_executed_rate_or_its_counterpart(tmp_path):
    source = """def fare(distance):
    if distance <= 6000:
        return 3
    if distance <= 12000:
        return 4
    if distance <= 22000:
        return 5
    if distance <= 32000:
        return 6
    return 6 + (distance - 32000) // 20000
"""
    prd = """## 2. Fare
- 6 kilometers (6000 meters) costs 3 yuan for the fare.
- 12 kilometers (12000 meters) costs 4 yuan for the fare.
- 22 kilometers (22000 meters) costs 5 yuan for the fare.
- 32 kilometers (32000 meters) costs 6 yuan for the fare.
- Extended fare over 32 kilometers increases by 1 yuan per additional 10 kilometers.
## 4. Fare
- Extended fare over 32 kilometers increases by 1 yuan per additional 20 kilometers.
"""
    pg = evidence(tmp_path, source, [([2, 4, 6, 8, 10], '')], prd=prd)
    assert pg['failing'][0]['linked_items'][0]['item'] == 5
    assert 'additional 20 kilometers' in render(pg, 3)



def test_python_syntax_location_selects_only_existing_public_file(tmp_path):
    pg = evidence(tmp_path, 'broken python !!', [([], 'File "/tmp/test_private/src/price.py", line 7\n'
                  'SyntaxError: private_marker')], interface='Top-level modules under src/:\nprice\n  fare()\n')
    block = render(pg, 3)
    assert 'price.py' in block and 'Top-level modules' in block
    assert 'private' not in block and 'SyntaxError' not in block and 'line 7' not in block


def test_specific_example_retains_boundary_rule_when_finding_alternatives(tmp_path):
    prd = """## 2. Ticket
- Each boundary belongs to the higher bracket under the left-closed rule.
  - Fare at 6000 meters is 3 yuan.
  - Fare at 12000 meters is 4 yuan.
## 4. Table
- Basic Fare: 3 yuan for 0-6 kilometers, 4 yuan for 6-12 kilometers.
"""
    pg = evidence(tmp_path, SOURCE, [([2, 3], 'AssertionError')], prd=prd)
    block = render(pg, 3)
    assert 'higher bracket' in block and 'Basic Fare' in block
    assert 'conflict between b2 and b3' not in block


def test_rates_for_two_unrelated_subjects_are_not_conflicts(tmp_path):
    pg = evidence(tmp_path, SOURCE, [([2, 4, 5], '')], prd="""## 2. Fare
- Fare over 32 kilometers: 1 yuan per additional 10 kilometers.
## 4. Logs
- Inspection over 32 kilometers: 1 tick per additional 20 kilometers.
""")
    assert 'Inspection' not in render(pg, 3)



def test_executed_class_links_its_own_contradictory_spec_even_with_sparse_name(tmp_path):
    source = """class Graph:
    def attach(self, source, dest):
        self.adj[source].append(dest)
"""
    pg = evidence(tmp_path, source, [([3], 'AssertionError')], prd="""## 2. Functional requirements
- The subway must build a complex network representation using a weighted directed graph with each connection listed once.
- Store each source.
- Record the source.
- Specify source and destination.
## 3. Technical requirements
- Use an undirected graph with adjacency lists.
""")
    text = render(pg, 3)
    assert 'directed graph' in text and 'undirected graph' in text and 'opposing terms' in text
