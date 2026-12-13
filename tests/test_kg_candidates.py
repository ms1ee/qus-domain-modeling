import json
from pathlib import Path

from kg.candidates import conflict_candidates, mapping_candidates
from kg.sources import index_prd


def test_neighbor_expansion_is_not_a_per_symbol_top_six_filter():
    doc = index_prd('\n'.join(f'- Ticket rule {i} costs {i} credits.' for i in range(9)), revision_id=0)
    proposals = [{'requirement_id': rid, 'symbol_id': 'ticket.price'} for rid in doc.items]
    manifest = mapping_candidates(doc, proposals, conflict_candidates(doc))
    assert len(manifest['candidates']) == 9
    assert {c['requirement_id'] for c in manifest['candidates']} == set(doc.items)


def test_same_topic_is_a_candidate_not_an_assumed_conflict():
    doc = index_prd('- Weekday ticket price is 4.\n- Weekend ticket price is 6.', revision_id=0)
    candidates = conflict_candidates(doc)
    assert candidates['possible_pair_count'] == 1
    assert candidates['exhaustive']
    assert len(candidates['candidates']) == 1
    assert 'verdict' not in candidates['candidates'][0]


def test_unrelated_or_empty_items_remain_explicitly_unreviewed():
    doc = index_prd('- Alpha builds houses.\n- Beta paints fences.\n- 123.', revision_id=0)
    manifest = conflict_candidates(doc)
    assert manifest['candidates'] == [] and not manifest['exhaustive']
    assert manifest['unreviewed_requirements'] == ['R0001', 'R0002', 'R0003']


def test_mapping_expansion_is_one_hop_not_recursive():
    doc = index_prd('A.\n\nB.\n\nC.', revision_id=0)
    pairs = {'candidates': [{'requirement_id': 'R0001', 'other_requirement_id': 'R0002'},
                            {'requirement_id': 'R0002', 'other_requirement_id': 'R0003'}]}
    seeds = [{'requirement_id': 'R0001', 'symbol_id': 'a.f'}]
    result = mapping_candidates(doc, seeds, pairs)
    assert [(r['requirement_id'], r['symbol_id']) for r in result['candidates']] == [('R0001','a.f'), ('R0002','a.f')]
    assert result['unreviewed_requirements'] == ['R0003']


def test_archived_fare_boundary_counterpart_can_enter_mapping_review():
    # Regression IDs occur only in this test, never in candidate selection/prompt code.
    root = Path(__file__).resolve().parents[1]
    doc = index_prd((root/'benchmark/44/consistent_defect_PRD.md').read_text(), revision_id=0)
    pairs = conflict_candidates(doc)
    assert any({r['requirement_id'], r['other_requirement_id']} == {'R0024', 'R0104'}
               for r in pairs['candidates'])
    candidates = mapping_candidates(doc, [{'requirement_id': 'R0024', 'symbol_id': 'fare_calculator.Sum_money'}], pairs)
    assert any(r['requirement_id'] == 'R0104' and r['symbol_id'] == 'fare_calculator.Sum_money'
               for r in candidates['candidates'])


def test_local_heading_neighbors_include_omitted_rule_without_recursive_growth():
    doc = index_prd('# Orders\n- Conversion.\n- Data fields.\n- Dispatch.\n- Limits.\n- Logging.\n'
                    '# Unrelated\n- Color palette.', revision_id=0)
    result = mapping_candidates(doc, [{'requirement_id': 'R0003', 'symbol_id': 'order.convert'}],
                                {'candidates': []})
    assert {c['requirement_id'] for c in result['candidates']} == {'R0002','R0003','R0004','R0005'}
    entry = next(c for c in result['candidates'] if c['requirement_id'] == 'R0002')
    assert entry['origins'] == ['local_context_of:R0003']


def test_archived_omitted_order_rules_get_candidates_without_becoming_verified_edges():
    root = Path(__file__).resolve().parents[1]
    doc = index_prd((root/'benchmark/29/consistent_defect_PRD.md').read_text(), revision_id=0)
    proposals = [{'requirement_id':'R0032','symbol_id':'order_model.Order._convert_to_grid_center'},
                 {'requirement_id':'R0033','symbol_id':'order.find_best_rider_for_order'}]
    rows = mapping_candidates(doc, proposals, conflict_candidates(doc))['candidates']
    for rid, sid in [('R0031','order_model.Order._convert_to_grid_center'), ('R0035','order.find_best_rider_for_order')]:
        assert any(c['requirement_id'] == rid and c['symbol_id'] == sid for c in rows)
    assert all('verdict' not in c for c in rows)
