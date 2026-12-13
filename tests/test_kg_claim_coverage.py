"""A compound requirement cannot receive a negative verdict after partial review."""
import json
import pytest
from kg.fragments import fragment_view
from kg.requests import RequestLedger, review_pair
from kg.schema import ResponseLimitError
from test_kg_requests import JsonLLM
from test_kg_structured_assessment import conflict_row


def bundle(payload, **kwargs):
    """A fake model's complete response for simple one-fragment pair fixtures."""
    row = conflict_row(payload['candidate']['candidate_id'], **kwargs)
    row.pop('candidate_id')
    return {'candidate_id': payload['candidate']['candidate_id'],
        'comparisons': [{'left_id': payload['requirements'][0]['fragments'][0]['id'],
                         'right_id': payload['requirements'][1]['fragments'][0]['id'], **row}],
        'unmatched_left': [], 'unmatched_right': []}


def exercise(tmp_path, response):
    candidate = {'candidate_id': 'C0001', 'requirement_id': 'R0001', 'other_requirement_id': 'R0002'}
    payload = {'candidate': candidate, 'requirements': [
        fragment_view({'id': 'R0001', 'text': '- Robot: serial (integer), speed (fixed at 7 m/s).', 'start': 20}),
        fragment_view({'id': 'R0002', 'text': '- Speed is fixed at 14 m/s.', 'start': 100})]}
    llm = JsonLLM([json.dumps({'assessments': [response(payload)]})])
    return review_pair(llm, candidate=candidate, payload=payload, purpose='kg_conflict',
        ledger=RequestLedger(tmp_path/'ledger'), max_response_retries=0, output_dir=tmp_path/'response')


def secondary(payload):
    value = bundle(payload)
    value['comparisons'][0]['left_id'] = 'R0001.F02'
    value['comparisons'][0]['left'].update(subject='robot', property='speed', condition='always', value='7 m/s')
    value['comparisons'][0]['right'].update(subject='robot', property='speed', condition='always', value='14 m/s')
    value['unmatched_left'] = [{'fragment_id': 'R0001.F01', 'status': 'no_counterpart',
                              'reason': 'The right item does not specify serial numbers.'}]
    return value


def test_old_single_property_response_cannot_silently_cover_compound_source(tmp_path):
    with pytest.raises(ResponseLimitError):
        exercise(tmp_path, lambda p: conflict_row())


def test_secondary_rule_conflict_is_retained_with_exact_source_spans(tmp_path):
    row = exercise(tmp_path, secondary)
    assert row['verdict'] == 'conflict'
    assert row['coverage']['complete']
    assert row['comparisons'][0]['left_source']['text'] == 'speed (fixed at 7 m/s).'
    assert row['comparisons'][0]['left_source']['start'] == 47
    assert row['comparisons'][0]['verdict'] == 'conflict'


def test_missing_fragment_cannot_publish_even_when_other_comparison_is_negative(tmp_path):
    def missing(payload):
        row = secondary(payload)
        row['comparisons'][0]['values_compatible'] = 'yes'
        row['unmatched_left'] = []
        return row
    with pytest.raises(ResponseLimitError):
        exercise(tmp_path, missing)


@pytest.mark.parametrize('change', ['foreign', 'duplicate', 'both_matched_and_unmatched'])
def test_bad_coverage_is_rejected(tmp_path, change):
    def bad(payload):
        row = secondary(payload)
        if change == 'foreign': row['comparisons'][0]['left_id'] = 'R9999.F01'
        elif change == 'duplicate': row['comparisons'] *= 2
        else: row['unmatched_left'].append({'fragment_id': 'R0001.F02', 'status': 'uncertain', 'reason': 'Unknown.'})
        return row
    with pytest.raises(ResponseLimitError):
        exercise(tmp_path, bad)


def test_unmatched_uncertainty_is_not_a_negative_verdict(tmp_path):
    def uncertain(payload):
        row = secondary(payload)
        row['comparisons'][0]['values_compatible'] = 'yes'
        row['unmatched_left'][0]['status'] = 'uncertain'
        return row
    assert exercise(tmp_path, uncertain)['verdict'] == 'uncertain'


def test_simple_pair_keeps_scalar_contract_and_attaches_coverage(tmp_path):
    candidate={'candidate_id':'C0001','requirement_id':'R0001','other_requirement_id':'R0002'}
    llm=JsonLLM([json.dumps({'assessments':[conflict_row()]})])
    result=review_pair(llm,candidate=candidate,payload={'candidate':candidate,'requirements':[
        {'id':'R0001','text':'The fare is 6 credits.'}, {'id':'R0002','text':'The fare is 7 credits.'}]},
        purpose='kg_conflict',ledger=RequestLedger(tmp_path/'ledger'),max_response_retries=0,
        output_dir=tmp_path/'response')
    assert result['verdict']=='conflict' and result['coverage']['complete']
    assert result['comparisons'][0]['left_source']['text']=='The fare is 6 credits.'
    assert '"comparisons"' not in llm.prompts[0].split('Input JSON:')[0]
