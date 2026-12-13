"""Pair contracts: separate responsibility, conditions and immutable evidence."""
import json

import pytest

from kg.requests import RequestLedger, review_pair
from kg.schema import ResponseLimitError
from test_kg_requests import JsonLLM


def mapping_row(identifier='M0001', relation='same_responsibility', alignment='different'):
    operations = {'same_responsibility': ('compute', 'same'), 'partial_responsibility': ('compute', 'partial'),
                  'different_responsibility': ('present', 'different'), 'uncertain': ('unknown', 'uncertain')}
    operation, relationship = operations[relation]
    return {'candidate_id': identifier, 'requirement_job': {'operation': 'compute', 'data': 'Ticket fare'},
            'code_job': {'operation': operation, 'data': 'Ticket fare'},
            'operation_relation': relationship, 'data_relation': 'same', 'value_alignment': alignment,
            'reason': 'The function computes a fare but uses a different increment.'}


def scope(lower, upper, lower_inclusive=True, upper_inclusive=True):
    return dict(quantity='distance', unit='km', lower=lower, upper=upper,
                lower_inclusive=lower_inclusive, upper_inclusive=upper_inclusive)


def conflict_row(identifier='C0001', overlap='yes', compatible='no', left_scope=None, right_scope=None):
    return {'candidate_id': identifier,
            'left': {'subject': 'ticket', 'property': 'fare', 'condition': 'distance rule',
                     'value': '6 credits', 'numeric_scope': left_scope},
            'right': {'subject': 'ticket', 'property': 'fare', 'condition': 'distance rule',
                      'value': '7 credits', 'numeric_scope': right_scope},
            'same_subject_property': 'yes', 'scope_overlap': overlap,
            'values_compatible': compatible, 'reason': 'The assigned conditions and values differ.'}


def assess(tmp_path, row, purpose):
    candidate = {'candidate_id': row['candidate_id'], 'requirement_id': 'R0001'}
    if purpose == 'kg_conflict':
        candidate['other_requirement_id'] = 'R0002'
    else:
        candidate['symbol_id'] = 'fare.pay'
    llm = JsonLLM([json.dumps({'assessments': [row]})])
    return review_pair(llm, candidate=candidate, payload={'candidate': candidate}, purpose=purpose,
        ledger=RequestLedger(tmp_path / 'ledger'), max_response_retries=0, output_dir=tmp_path / 'response')


@pytest.mark.parametrize('relation,alignment,want', [
    ('same_responsibility', 'different', 'related'),
    ('partial_responsibility', 'different', 'related'),
    ('different_responsibility', 'matching', 'unrelated'),
    ('uncertain', 'matching', 'uncertain'),
])
def test_mapping_depends_on_responsibility_not_numeric_agreement(tmp_path, relation, alignment, want):
    row = assess(tmp_path, mapping_row(relation=relation, alignment=alignment), 'kg_link')
    assert row['verdict'] == want
    assert row['value_alignment'] == alignment


def test_exact_boundary_and_open_range_cannot_publish_conflict(tmp_path):
    # Even an inconsistent model's overlap=yes must not publish a conflict edge.
    row = conflict_row(left_scope=scope(32, 32), right_scope=scope(32, None, False, None))
    result = assess(tmp_path, row, 'kg_conflict')
    assert result['verdict'] == 'uncertain'
    assert result['scope_guard'] == 'disjoint_numeric_scopes'


@pytest.mark.parametrize('overlap,compatible,want', [
    ('yes', 'no', 'conflict'), ('no', 'no', 'not_conflict'),
    ('no', 'uncertain', 'not_conflict'),
    ('yes', 'yes', 'not_conflict'), ('uncertain', 'no', 'uncertain'),
])
def test_conflict_requires_overlap_and_incompatible_values(tmp_path, overlap, compatible, want):
    row = conflict_row(overlap=overlap, compatible=compatible)
    if overlap == 'no':
        row['left']['condition'] = 'on weekdays'
        row['right']['condition'] = 'on weekends'
    result = assess(tmp_path, row, 'kg_conflict')
    assert result['verdict'] == want


def test_value_comparison_is_unused_for_different_subjects(tmp_path):
    row=conflict_row()
    row['same_subject_property']='no'
    result=assess(tmp_path,row,'kg_conflict')
    assert result['verdict']=='not_conflict'
    assert result['value_comparison_used'] is False


def test_overlap_inclusive_boundary_is_not_disjoint(tmp_path):
    result = assess(tmp_path, conflict_row(left_scope=scope(32, 32),
        right_scope=scope(32, None, True, None)), 'kg_conflict')
    assert result['verdict'] == 'conflict'


@pytest.mark.parametrize('changed', [{'lower': float('nan')}, {'lower': True},
    {'lower': 40, 'upper': 32}, {'lower_inclusive': 'true'}])
def test_invalid_numeric_scope_is_rejected(tmp_path, changed):
    row = conflict_row(left_scope={**scope(32, 32), **changed})
    with pytest.raises(ResponseLimitError):
        assess(tmp_path, row, 'kg_conflict')


def test_conflict_evidence_survives_graph_ranking_and_edit_context():
    from test_kg_ranking import scenario
    from kg.editing import build_edit_context
    from kg.ranking import diagnose
    from kg.schema import SourceRegistry
    doc, graph, validation = scenario()
    a, _, c = doc.items
    for _, _, edge in graph.graph.edges(data=True):
        if edge['relation'] == 'conflicts_with':
            edge['anchors'][0].update(reason='Two incompatible fares in the same condition.',
                pair_assessment=conflict_row())
    diagnostic = diagnose(graph, validation)
    context = build_edit_context(document=doc, registry=SourceRegistry({}), diagnostic=diagnostic,
        validation=validation, history=[], artifacts={})
    evidence = context['conflict_evidence'][0]
    assert evidence['requirement_id'] == a and evidence['other_requirement_id'] == c
    assert evidence['prd_quote'] == 'First rule.' and evidence['other_quote'] == 'Other rule.'
    assert evidence['pair_assessment']['scope_overlap'] == 'yes'
    assert evidence['method'] == 'llm_inferred' and evidence['diagnostic_only'] is True
    assert evidence['prd_hash'] == doc.sha256
    assert evidence['reason'] == 'Two incompatible fares in the same condition.'
