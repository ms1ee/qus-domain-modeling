"""Prompt-only pairing and grounded revision guidance for Level 3."""
import pytest

from provenance.evidence import request_evidence
from test_provenance_v3 import PRIVATE, SOURCE, IMPORT, sample
from test_provenance_v4 import LINK, BOTH, NETWORK, call, checks


@pytest.mark.parametrize('module, initializer, body, needle', [
    ('shop.orders', 'shop/orders/__init__.py', 'from .items import Item', 'same import name'),
    ('orders', 'orders/__init__.py', 'from .items import Item', 'same import name'),
    ('shop.orders', 'shop/__init__.py', '<!-- Oops -->', 'cannot be parsed'),
    ('orders', 'orders/__init__.py', '<![CDATA[', 'cannot be parsed'),
])
def test_public_package_and_module_conflicts(tmp_path, module, initializer, body, needle):
    syntax = 'parsed' in needle
    error = (f'File "/tmp/src/{initializer}", line 1\nSyntaxError: {PRIVATE}' if syntax else
             f"ImportError: cannot import name '{PRIVATE}' from '{module}' (/tmp/src/{initializer})")
    args = sample(tmp_path, interface='Top-level modules under src/:\n' + module,
                  cases=[('missing', error, {})])
    file = tmp_path / 'src' / initializer
    file.parent.mkdir(parents=True)
    file.write_text(body)
    if not syntax:
        file.parent.with_suffix('.py').write_text('class Item: pass')
    _, views, _ = request_evidence({}, *args)
    assert initializer in views[3] and needle in views[3]
    assert PRIVATE not in views[3] and '/tmp/' not in views[3] and 'relative import' not in views[3]


def test_replay_has_prompt_only_indices_and_no_rejected_response_text():
    from initial import replay_history
    rounds = [{'round': 0, 'validation_round': 0, 'active_validation_round': 0,
               'response_retry': 0, 'response_status': 'complete'},
              {'round': 1, 'repeat_of_round': 0, 'validation_round': 1,
               'active_validation_round': 0, 'rollback_to_round': 0, 'response_retry': 0}]
    history = replay_history(('empty_response', 'format_error'), 'a'*64, rounds)
    assert [row['round'] for row in history] == [0, 1, 2, 3]
    assert history[1]['response_status'] == 'format_error'
    assert history[1]['repeat_of_round'] == 0
    assert history[2]['response_retry'] == 2
    assert history[3]['validation_round'] == 3
    assert history[3]['active_validation_round'] == history[3]['rollback_to_round'] == 2
    assert history[3]['repeat_of_round'] == 2 and history[3]['response_retry'] == 0
    assert rounds[0]['round'] == 0 and rounds[1]['rollback_to_round'] == 0


def test_import_escalation_per_evaluation_works_across_line_shifts(tmp_path):
    cache = {}
    for n in range(4):
        args = sample(tmp_path, revision=n, source='# note\n'*n + SOURCE,
                      cases=[('a', IMPORT, {}), ('b', IMPORT, {})])
        graph, views, _ = request_evidence(cache, *args)
        text = views[3]
        assert graph['failing'][0]['interface_links'][0]['findings'][0]['streak'] == n+1
        assert ('Still present' in text) == (n >= 1)
        assert ('2 blocked' in text) == (n >= 2)
        assert ('Resolve this first' in text) == (n >= 3)
        assert PRIVATE not in text and 'ImportError' not in text
        assert request_evidence(cache, *args)[1] == views
    request_evidence(cache, *sample(tmp_path, revision=5, source='from models import Edge',
                                    cases=[('a', IMPORT, {})]))
    assert 'Still present' not in request_evidence(cache, *sample(tmp_path, revision=6,
                                                    cases=[('a', IMPORT, {})]))[1][3]


def test_new_syntax_failure_is_not_the_same_as_last_error(tmp_path):
    cache = {}
    for n, code in enumerate(('if :', 'if :', 'def (')):
        args = sample(tmp_path, revision=n, source=code,
                      cases=[('a', 'src/price.py:1: SyntaxError: '+PRIVATE, {})])
        text = request_evidence(cache, *args)[1][3]
        assert ('Still present' in text) == (n == 1)
        assert PRIVATE not in text


def test_shared_blockers_get_a_single_first_action(tmp_path):
    cache = {}
    for n in range(4):
        _, views, _ = request_evidence(cache, *sample(tmp_path, revision=n))
    assert views[3].count('Resolve this first') == 1
    assert views[3].count('Review first') == 1


def test_feedback_tracks_prior_attempts_without_changing_cached_evidence(tmp_path):
    cache = {}
    call(tmp_path, cache=cache)
    pg, views, _ = call(tmp_path, cache=cache, n=1)
    c = checks(pg)['direction']
    assert 'No observed trial' in views[3]
    args = sample(tmp_path, source=LINK, revision=1, prd=NETWORK)
    previous = [{'round': 2, 'rollback_to_round': 1, 'kg_effect': {
        'patterns': [{**c, 'after': 'both'}], 'regressed': ['safe']}}]
    new, feedback, meta = request_evidence(cache, *args, records=previous, offset=1)
    assert not meta['built'] and pg['source_hash'] == new['source_hash']
    assert 'No observed trial' not in feedback[3]
    assert 'request 3' in feedback[3] and 'rolled back' in feedback[3]
    assert 'previous requests 1' in feedback[3]
    assert 'No observed trial' in request_evidence(cache, *args)[1][3]
    assert PRIVATE not in feedback[3]


def test_protects_observed_passing_paths_and_reports_losses(tmp_path):
    from provenance.review import compare_revision
    args = sample(tmp_path, source=LINK, prd=NETWORK, cases=[('route', 'AssertionError', {'price.py':[3]})])
    args[3]['items']['safe'] = {'status':'pass','cases':[
        {'node':PRIVATE, 'status':'pass', 'pg_lines':{'price.py':[3]}}]}
    records = [{'round': 1, 'kg_effect': {'regressed': ['route', 'safe']}}]
    graph, views, _ = request_evidence({}, *args, records=records)
    assert graph['passing_functions']['price.py::Graph.connect'] == ['safe']
    assert 'Keep passing' in views[3] and 'previously passed' in views[3]
    assert 'route' in views[3] and 'safe' in views[3] and PRIVATE not in views[3]
    (tmp_path/'src/price.py').write_text(BOTH)
    counts, effect = compare_revision(graph, 3, tmp_path/'src')
    assert counts['passing_function_changes'] == counts['passing_function_comparisons'] == 1
    assert effect['changed_passing_functions'] == ['price.py::Graph.connect']


def test_conflicting_evidence_does_not_direct_an_alternative(tmp_path):
    cache = {}
    for n in range(4):
        _, views, _ = call(tmp_path, cache=cache, n=n, prd=NETWORK.split('- Network connections')[0])
        assert 'No observed trial' not in views[3] and 'Prioritize a different' not in views[3]
