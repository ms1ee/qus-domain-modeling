"""Short real-world requirements need explicit absence and actionable corrections."""
from copy import deepcopy
import json

import pytest

from kg.pair_protocol import validate_assessment
from kg.requests import RequestLedger, review_pair
from kg.schema import ResponseLimitError
from test_kg_requests import JsonLLM
from test_kg_structured_assessment import conflict_row


CANDIDATE = {'candidate_id': 'C0005', 'requirement_id': 'R0067', 'other_requirement_id': 'R0068'}
PAYLOAD = {'candidate': CANDIDATE, 'requirements': [
    {'id': 'R0067', 'text': '  - Path calculation exception handling',
     'parent_heading': 'Command-Line Interface',
     'list_context': [{'id': 'R0064', 'text': 'Supports multi-level error handling mechanisms:'}]},
    {'id': 'R0068', 'text': '  - Fare calculation exception handling',
     'parent_heading': 'Command-Line Interface',
     'list_context': [{'id': 'R0064', 'text': 'Supports multi-level error handling mechanisms:'}]},
]}


def short_response(condition='', value=''):
    return {'assessments': [{
        'candidate_id': 'C0005',
        'left': {'subject': 'path calculation', 'property': 'exception handling',
                 'condition': condition, 'value': value, 'numeric_scope': None},
        'right': {'subject': 'fare calculation', 'property': 'exception handling',
                  'condition': condition, 'value': value, 'numeric_scope': None},
        'same_subject_property': 'no', 'scope_overlap': 'uncertain',
        'values_compatible': 'not_applicable',
        'reason': 'Different calculation subjects have separate exception handling responsibilities.'}]}


def review(tmp_path, llm, payload=PAYLOAD, retries=1):
    return review_pair(llm, candidate=CANDIDATE, payload=payload, purpose='kg_conflict',
        ledger=RequestLedger(tmp_path/'ledger'), max_response_retries=retries,
        output_dir=tmp_path/'pair')


def test_short_requirement_recovery_identifies_all_blank_fields_and_preserves_rejected_response(tmp_path):
    bad = json.dumps(short_response())
    llm = JsonLLM([bad, json.dumps(short_response('not_specified', 'exception handling required'))])
    result = review(tmp_path, llm)
    assert result['verdict'] == 'not_conflict' and result['coverage']['complete']
    assert result['comparisons'][0]['left']['condition'] == 'not_specified'
    rejection = json.loads((tmp_path/'pair/rejection-0.json').read_text())
    assert {e['path'] for e in rejection['field_errors']} == {
        'assessments[0].left.condition', 'assessments[0].left.value',
        'assessments[0].right.condition', 'assessments[0].right.value'}
    assert rejection['rejected_response'] == bad
    assert all(e['repair'] for e in rejection['field_errors'])
    correction = json.loads(llm.prompts[1].split('\nCorrection request 1:\n', 1)[1])
    assert correction == rejection


@pytest.mark.parametrize('field,marker,overlap', [
    ('condition', 'not_specified', 'yes'), ('condition', 'not_specified', 'no'),
    ('condition', 'not_applicable', 'yes'), ('value', 'not_specified', 'yes'),
    ('value', 'not_applicable', 'yes'),
])
def test_missing_required_evidence_cannot_publish_conflict_or_nonconflict(field, marker, overlap):
    row = conflict_row(overlap=overlap)
    row['left'][field] = marker
    result = validate_assessment({'assessments': [row]},
        {'candidate_id': 'C0001'}, 'kg_conflict')
    assert result['verdict'] == 'uncertain'
    assert result['value_comparison_used'] is False
    assert result['assessment_guard']


def test_different_subjects_do_not_require_irrelevant_conditions_or_values():
    value = short_response('not_applicable', 'not_applicable')
    result = validate_assessment(value, CANDIDATE, 'kg_conflict')
    assert result['verdict'] == 'not_conflict'
    assert result['value_comparison_used'] is False
    assert value['assessments'][0]['left']['value'] == 'not_applicable'


def test_known_disjoint_conditions_do_not_require_a_value_comparison():
    row = conflict_row(overlap='no', compatible='not_applicable')
    row['left'].update(condition='weekdays', value='not_applicable')
    row['right'].update(condition='weekends', value='not_specified')
    assert validate_assessment({'assessments': [row]}, {'candidate_id': 'C0001'},
        'kg_conflict')['verdict'] == 'not_conflict'


def test_compound_correction_points_to_the_invalid_comparison(tmp_path):
    payload = deepcopy(PAYLOAD)
    payload['requirements'][0]['text'] = 'Path calculation exception handling; log failures.'
    scalar = short_response()['assessments'][0]
    scalar.pop('candidate_id')
    pair = {'candidate_id': 'C0005', 'comparisons': [
        {'left_id': 'R0067.F01', 'right_id': 'R0068.F01', **scalar}],
        'unmatched_left': [{'fragment_id': 'R0067.F02', 'status': 'no_counterpart',
                            'reason': 'No matching logging rule on the right.'}], 'unmatched_right': []}
    good = deepcopy(pair)
    for side in ('left', 'right'):
        good['comparisons'][0][side].update(condition='not_specified', value='exception handling required')
    llm = JsonLLM([json.dumps({'assessments': [pair]}), json.dumps({'assessments': [good]})])
    assert review(tmp_path, llm, payload)['verdict'] == 'not_conflict'
    errors = json.loads((tmp_path/'pair/rejection-0.json').read_text())['field_errors']
    assert {e['path'] for e in errors} == {
        f'assessments[0].comparisons[0].{side}.{field}'
        for side in ('left', 'right') for field in ('condition', 'value')}


def test_repeated_invalid_response_stays_bounded_and_retries_identify_attempt(tmp_path):
    raw = json.dumps(short_response())
    llm = JsonLLM([raw, raw, raw])
    original_settings = deepcopy(llm.settings)
    with pytest.raises(ResponseLimitError):
        review(tmp_path, llm, retries=2)
    assert len(llm.prompts) == 3
    assert llm.prompts[1] != llm.prompts[2]
    assert llm.settings == original_settings
    assert len(RequestLedger(tmp_path/'ledger').entries()) == 3


@pytest.mark.parametrize('bad', ['', '{"assessments": [broken json]}'])
def test_pair_json_rejection_retains_original_text_for_correction(tmp_path, bad):
    llm = JsonLLM([bad, json.dumps(short_response('not_specified', 'exception handling required'))])
    assert review(tmp_path, llm)['verdict'] == 'not_conflict'
    rejection = json.loads((tmp_path/'pair/rejection-0.json').read_text())
    assert rejection['rejected_response'] == bad
    assert rejection['rejected_response_truncated'] is False
