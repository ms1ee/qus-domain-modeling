"""Behavioral evidence is inferred only from selected requirements and public code."""
import json

import pytest

from provenance.evidence import request_evidence
from test_provenance_v3 import sample, PRIVATE

NETWORK = """## 2. Paths
- The transit network stores a directed graph of connections.
## 3. Architecture
- The transit network stores an undirected graph of connections.
- Network connections are bidirectional.
"""
LINK = """class Graph:
    def connect(self, arc):
        self.routes[arc.source].append(arc)
"""
BOTH = LINK + '        self.routes[arc.target].append(Arc(arc.target, arc.source))\n'
STEPS = """## 2. Prices
- The fare over 18 km increases every 4 km, e.g., 18-26 km, 26-34 km.
- Boundaries use the next higher tier (left-closed, right-open).
  - Fare at 18 km is in the previous tier.
## 4. Prices
- The fare over 18 km increases every 8 km.
"""
PUBLIC = "price\n  fare(distance)  # distance in meters"
FORMULA = """import math
def fare(distance):
    if distance <= 18000:
        return 1
    delta = distance - 18000
    return 1 + math.ceil(delta / 4000)
"""


def call(root, source=LINK, prd=NETWORK, *, cache=None, n=0, interface=PUBLIC, metrics=('route',), lines=None):
    if lines is None:
        lines = list(range(1, len(source.splitlines())+1))
    args = sample(root, source=source, prd=prd, revision=n, interface=interface,
                  cases=[(mid, 'AssertionError: ' + PRIVATE, {'price.py':lines}) for mid in metrics])
    return request_evidence({} if cache is None else cache, *args)


def checks(pg):
    return {c['kind']: c for c in pg['failing'][0]['reviews']}


def test_one_focus_and_one_local_direction_hint_per_group(tmp_path):
    pg, views, meta = call(tmp_path, metrics=('a','b'))
    check = checks(pg)['direction']
    assert check['via'] == 'price.py::Graph.connect' and check['line'] == 3
    assert check['value'] == 'forward' and check['target'] == 'both' and check['recommend']
    assert meta['behavior_candidates'] == 1
    text = views[3]
    assert text.count('Review first') == 1 and 'a, b' in text and 'reverse' in text and 'callers' in text
    assert PRIVATE not in text and 'AssertionError' not in text
    assert 'Review first' not in views[1] and 'reverse' not in views[1]


def test_no_vote_for_balanced_or_missing_corroboration_and_no_overclaim(tmp_path):
    for prd in [NETWORK.split('- Network connections')[0],
                NETWORK + '- Transit network links are unidirectional.\n']:
        pg, views, _ = call(tmp_path, prd=prd)
        assert not checks(pg)['direction']['recommend']
        assert 'Consider' not in views[3]
    for code in (BOTH, LINK.replace('.source', '.unknown'), LINK.replace('.append(arc)', '.append(other)')):
        assert 'direction' not in checks(call(tmp_path, code)[0])


def test_only_consecutive_active_observations_escalate(tmp_path):
    cache = {}
    for n in range(4):
        graph, views, _ = call(tmp_path, LINK + '# note\n'*n, cache=cache, n=n)
        assert checks(graph)['direction']['streak'] == n + 1
        assert ('unchanged logic' in views[3]) == (n >= 2)
        assert ('Prioritize a different' in views[3]) == (n >= 3)
        assert not call(tmp_path, cache=cache, n=n)[2]['built']
    call(tmp_path, BOTH, n=5, cache=cache)
    assert checks(call(tmp_path, n=6, cache=cache)[0])['direction']['streak'] == 1
    assert checks(call(tmp_path, n=7)[0])['direction']['streak'] == 1


def test_rate_alternative_and_exact_boundary_are_separate(tmp_path):
    pg, views, _ = call(tmp_path, FORMULA, STEPS)
    review = checks(pg)
    assert {'rate','rounding','boundary'} <= set(review)
    assert review['rate']['target'] == 8000 and review['rate']['recommend']
    assert 'exact multiples' in views[3] and '18000' in views[3] and '8000' in views[3]
    assert 'rounding' in checks(call(tmp_path, FORMULA.replace('4000','8000'), STEPS)[0])
    revised = FORMULA.replace('<=','<').replace('math.ceil(delta / 4000)', '(delta // 8000 + 1)')
    assert not checks(call(tmp_path, revised, STEPS)[0])
    assert not checks(call(tmp_path, FORMULA, STEPS, lines=[4])[0])


def test_integer_ceiling_and_minutes_in_seconds(tmp_path):
    code = FORMULA.replace('math.ceil(delta / 4000)', '(delta + 3999) // 4000')
    assert 'rounding' in checks(call(tmp_path, code, STEPS)[0])
    code = FORMULA.replace('18000', '1080').replace('4000', '240').replace('distance', 'duration')
    graph, _, _ = call(tmp_path, code, STEPS.replace(' km',' minutes'),
                       interface='price\n  fare(duration)  # duration in seconds')
    assert checks(graph)['rate']['target'] == 480
    # Incompatible public units and uncorroborated rates must not produce a recommendation.
    graph, _, _ = call(tmp_path, FORMULA, STEPS, interface=PUBLIC.replace('meters', 'seconds'))
    assert 'rate' not in checks(graph)
    graph, _, _ = call(tmp_path, FORMULA, STEPS.replace('26-34', '26-38'))
    assert not checks(graph)['rate']['recommend']


def test_unused_public_settings_and_dynamic_access_abstention(tmp_path):
    interface = 'price\n  SearchConfig()  # attrs: max_stops, mystery\n  route(config)'
    prd = '## 2. Travel\n- Route calculation supports max_stops as a configuration option.'
    code = """class SearchConfig:
    def __init__(self):
        self.max_stops = None
        self.mystery = None

def route(config):
    return 1
"""
    def run(src):
        return checks(call(tmp_path, src, prd, interface=interface)[0])
    assert 'max_stops' in run(code)['option']['detail']
    assert 'mystery' not in run(code)['option']['detail']
    for read in ('config.max_stops', 'getattr(config, name)', 'vars(config)', 'config.__dict__'):
        assert 'option' not in run(code.replace('return 1', 'return ' + read))


@pytest.mark.parametrize('source,prd,kind', [
    ('def rank_orders(orders): return sorted(orders, reverse=True)',
     'Rank orders in ascending order.', 'ordering'),
    ('def eligible(users, blocked): return [user for user in users if user in blocked]',
     'Eligible users must exclude blocked users.', 'filter'),
    ('def finish(order): order.state = 8', 'Finish sets order state to 7.', 'state'),
])
def test_other_domains_require_explicit_predicates(tmp_path, source, prd, kind):
    assert kind in checks(call(tmp_path, source, '## 2. Rules\n- ' + prd)[0])
    assert kind not in checks(call(tmp_path, source, '## 2. Rules\n- Describe the project.')[0])


def test_behavior_accounting_uses_only_displayed_evidence_and_matching_functions(tmp_path):
    pg, _, _ = call(tmp_path, metrics=('a','b'))
    from provenance.review import compare_revision
    def compare(source, limit=3):
        (tmp_path/'src/price.py').write_text(source)
        return compare_revision(pg, limit, tmp_path/'src')[0]
    note = LINK.replace('        self.', '        """Description."""\n        self.') + '# test\n'
    for src in (note, LINK + '    def other(self): return 0\n'):
        result = compare(src)
        assert result['function_changes'] == result['pattern_changes'] == 0
        assert result['function_comparisons'] == result['pattern_comparisons'] == 1
    result = compare(BOTH)
    assert result['function_changes'] == result['pattern_changes'] == 1
    assert result['alternative_adoptions'] == result['alternative_offers'] == 1
    assert result['mismatch_resolutions'] == result['mismatch_comparisons'] == 1
    assert compare(BOTH, 1)['alternative_offers'] == 0
    assert compare(BOTH, 0)['function_comparisons'] == 0
    unknown = compare('bad syntax !')
    assert unknown['function_changes'] == unknown['pattern_comparisons'] == 0
    assert unknown['alternative_adoptions'] == unknown['mismatch_resolutions'] == 0


def test_function_and_item_metrics_reach_run_and_ignore_retries(tiny_benchmark, tmp_path):
    from generate import run_once
    from test_provenance import benchmark, PRD
    from test_repair import code, FakeLLM, GOOD, BAD
    benchmark(tiny_benchmark)
    state = run_once(FakeLLM([code('4'), '', BAD, GOOD]), '44', PRD, False, tmp_path/'trial',
                     feedback_level=3, max_repairs=2)
    from experiment import KG_POLICY
    assert state['identity']['kg_policy'] == KG_POLICY
    assert state['kg_function_comparisons'] == state['kg_function_changes'] == 2
    assert state['kg_pattern_change_rate'] is None
    assert state['kg_persistent_failures'] == 1
    assert state['rounds'][2]['kg_effect']['regressed'] == ['6.2']
    assert state['rounds'][3]['kg_effect']['improved'] == ['6.1']
    assert 'kg_effect' not in state['rounds'][1]
    result = json.loads((tmp_path/'trial/result.json').read_text())
    assert result['kg_function_change_rate'] == 1


def test_reverse_object_constructed_in_a_separate_statement(tmp_path):
    code = LINK + ('        back = Arc(arc.target, arc.source)\n'
                   '        self.routes[back.source].append(back)\n')
    assert 'direction' not in checks(call(tmp_path, code)[0])


def test_report_offset_independently_and_ignore_irrelevant_divisions(tmp_path):
    wrong = FORMULA.replace('distance - 18000', 'distance - 16000')
    check = checks(call(tmp_path, wrong, STEPS)[0])['offset']
    assert (check['value'], check['target']) == (16000, 18000)
    unrelated = FORMULA.replace('delta / 4000', 'capacity / 365')
    assert 'rounding' not in checks(call(tmp_path, unrelated, STEPS)[0])
    negated = STEPS.replace('Boundaries use', 'Boundaries must not use')
    assert 'boundary' not in checks(call(tmp_path, FORMULA, negated)[0])


def test_feedback_avoids_unrelated_scale_and_ambiguous_assignments(tmp_path):
    other = FORMULA.replace('distance <=', 'balance <=')
    assert 'boundary' not in checks(call(tmp_path, other, STEPS)[0])
    code = 'def fare(distance):\n    step = 4000\n    return math.ceil(distance / step)\n'
    assert 'rate' in checks(call(tmp_path, code, STEPS)[0])
    assert 'rate' not in checks(call(tmp_path, code.replace('return', 'step = 9000\n    return'), STEPS)[0])


def test_direction_when_reverting_cached_source_uses_the_restored_history(tmp_path):
    cache = {}
    call(tmp_path, cache=cache, n=0)
    call(tmp_path, BOTH, cache=cache, n=1)
    call(tmp_path, cache=cache, n=0)
    assert checks(call(tmp_path, cache=cache, n=3)[0])['direction']['streak'] == 2


def test_guarded_transition_and_primary_versus_secondary_rank_key(tmp_path):
    code = """def advance(worker):
    if worker.state == 4:
        worker.state = 6
    elif worker.state == 6:
        worker.state = 2
"""
    prd = '## 2. Worker state transitions\n- Busy (6) → Idle (1) on completion.\n- Idle (1) → Ready (2) on release.'
    change = checks(call(tmp_path, code, prd)[0])['transition']
    assert change['value'] == 2 and change['target'] == 1 and change['line'] == 5
    code = 'def select_worker(workers): return min(workers, key=lambda w: (w.distance, len(w.tasks)))'
    prd = '## 2. Workers\n- Select the worker with the fewest tasks.'
    check = checks(call(tmp_path, code, prd)[0])['priority']
    assert 'tasks' in check['detail'] and not check['recommend']
    assert 'priority' not in checks(call(tmp_path, code.replace('w.distance, len(w.tasks)', 'len(w.tasks), w.distance'), prd)[0])


def test_filters_identify_possible_competing_exception_without_choosing_it(tmp_path):
    code = """def eligible(users, prize):
    pool = []
    for user in users:
        if user.group not in prize.avoid_groups:
            pool.append(user)
    return pool
"""
    doc = """## 2. Eligible users
- Exclude members of avoidance groups from the pool.
- The members of avoidance groups remain eligible for the pool.
"""
    review = checks(call(tmp_path, code, doc)[0])['filter']
    assert not review['recommend'] and len(review['refs']) == 2
    assert 'filter' not in checks(call(tmp_path, code, doc.split('- The')[0])[0])


def test_measurement_does_not_override_the_unit_of_a_different_parameter(tmp_path):
    second = FORMULA.replace('fare(distance)', 'fare(distance, balance)').replace('distance <=', 'balance <=')
    pg = call(tmp_path, second, STEPS, interface=PUBLIC.replace('fare(distance)', 'fare(distance, balance)'))[0]
    assert 'rate' in checks(pg) and 'boundary' not in checks(pg)


def test_static_fallback_and_unverified_options_do_not_force_a_choice(tmp_path):
    code = 'def price_total(amount): return amount'
    pg, views, _ = call(tmp_path, code, '## 2. Prices\n- Compute the price total.')
    assert not checks(pg)
    assert 'Review first' in views[3] and 'price_total' in views[3]
    assert 'Consider' not in views[3]


def test_unconfirmed_interpretations_are_not_counted_as_resolved(tmp_path):
    from provenance.review import compare_revision
    pg = call(tmp_path, prd=NETWORK.split('- Network connections')[0])[0]
    (tmp_path/'src/price.py').write_text(BOTH)
    counts, _ = compare_revision(pg, 3, tmp_path/'src')
    assert counts['pattern_changes'] == 1
    assert counts['alternative_adoptions'] == counts['mismatch_resolutions'] == 0


def test_unknown_step_size_is_not_bound_to_an_unrelated_rate(tmp_path):
    code = FORMULA.replace('4000', '375')
    review = checks(call(tmp_path, code, STEPS)[0])
    assert 'rate' not in review and 'rounding' not in review


def test_grouped_prompt_and_counters_agree_when_support_differs_by_metric(tmp_path):
    from provenance.review import compare_revision, review_lines
    pg, _, _ = call(tmp_path, metrics=('a', 'b'))
    check = pg['failing'][1]['reviews'][0]
    check.update(streak=4, recommend=False, basis='static')
    text = '\n'.join(review_lines(pg))
    assert 'Consider' not in text and 'Prioritize a different' not in text
    assert 'static' in text and 'coverage' in text
    (tmp_path/'src/price.py').write_text(BOTH)
    counts, _ = compare_revision(pg, 3, tmp_path/'src')
    assert counts['alternative_offers'] == counts['alternative_adoptions'] == 0


def test_opposite_sort_rules_do_not_create_an_unqualified_suggestion(tmp_path):
    code = 'def rank_orders(orders): return sorted(orders, reverse=True)'
    doc = '## 2. Orders\n- Rank orders in ascending order.\n- Rank orders in descending order.'
    graph = call(tmp_path, code, doc)[0]
    assert not any(c['recommend'] for c in checks(graph).values())
