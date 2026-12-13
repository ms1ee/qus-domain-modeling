"""Malformed suffixes and incompatible fragment assignments observed in the 44 pilot."""
import json

import pytest

from kg.requests import RequestLedger, request_json, review_pair
from kg.results import summarize_kg_trial
from kg.schema import ResponseLimitError
from test_kg_requests import JsonLLM
from test_kg_structured_assessment import conflict_row


def check_pair(root, replies):
    candidate = {'candidate_id': 'C0100', 'requirement_id': 'R0056', 'other_requirement_id': 'R0102'}
    return review_pair(JsonLLM(replies), candidate=candidate, payload={'candidate': candidate},
        purpose='kg_conflict', ledger=RequestLedger(root), max_response_retries=len(replies)-1,
        output_dir=root/'pair')


@pytest.mark.parametrize('suffix', ['}}]', '}}]}'])
def test_only_terminal_delimiters_are_repaired_and_raw_answer_is_preserved(tmp_path, suffix):
    row = conflict_row('C0100')
    row.update(same_subject_property='no', values_compatible='not_applicable',
               reason='Different subjects, including literal "}}]" and a slash \\ in text.')
    good = json.dumps({'assessments': [row]})
    raw = good[:-3] + suffix
    answer = check_pair(tmp_path, [raw])
    assert answer['verdict'] == 'not_conflict' and answer['reason'] == row['reason']
    assert (tmp_path/'calls/00000-kg_conflict/response.txt').read_text() == raw
    audit = json.loads((tmp_path/'pair/recovery-0.json').read_text())
    assert audit['corrected_response'] == good and audit['accepted'] is True
    summary = summarize_kg_trial({'revisions': []}, RequestLedger(tmp_path))
    assert summary['json_recovery_count'] == 1
    assert summary['response_retry_count'] == summary['response_rejection_count'] == 0


@pytest.mark.parametrize('case', ['truncation', 'extra_text', 'missing_comma', 'wrong_id',
                                   'duplicate_key', 'two_documents', 'unterminated_string'])
def test_recovery_never_invents_or_overwrites_evidence(tmp_path, case):
    good = json.dumps({'assessments': [conflict_row('C0100')]})
    raw = {'truncation': good[:-1], 'extra_text': good + ' trailing text',
           'missing_comma': good.replace(', "left"', ' "left"'),
           'wrong_id': good.replace('C0100', 'C0001')[:-3] + '}}]',
           'duplicate_key': good.replace('"candidate_id":', '"candidate_id":"C9999","candidate_id":'),
           'two_documents': good + good, 'unterminated_string': good[:-4] + '}}]'}[case]
    with pytest.raises(ResponseLimitError):
        check_pair(tmp_path, [raw])
    assert not (tmp_path/'pair/response-0.json').exists()


def test_internal_validator_failure_is_not_a_retryable_format_error(tmp_path):
    def broken(value):
        raise KeyError('runner invariant')
    with pytest.raises(KeyError, match='runner invariant'):
        request_json(JsonLLM(['{}']), purpose='kg_conflict', prompt='one', validate=broken,
                     ledger=RequestLedger(tmp_path), max_response_retries=0, output_dir=tmp_path/'pair')


@pytest.mark.parametrize('purpose', ['prd_edit', 'prd_verify'])
def test_recovery_is_never_used_to_authorize_an_edit(tmp_path, purpose):
    with pytest.raises(ResponseLimitError):
        request_json(JsonLLM(['{"checks":[{"x":1}}]']), purpose=purpose, prompt='edit',
                     validate=lambda value:value, ledger=RequestLedger(tmp_path),
                     max_response_retries=0, output_dir=tmp_path/'pair')
    assert not (tmp_path/'pair/recovery-0.json').exists()


def test_missing_stop_is_not_a_recoverable_delimiter_error(tmp_path):
    class Truncated:
        def chat(self, prompt):
            return '{"links":[]}}', {'response_complete':False,'stop_reason':'max_tokens'}
    with pytest.raises(ResponseLimitError):
        request_json(Truncated(), purpose='kg_link', prompt='links', validate=lambda value:value,
                     ledger=RequestLedger(tmp_path), max_response_retries=0, output_dir=tmp_path/'pair')
    assert not (tmp_path/'pair/recovery-0.json').exists()


def test_recovery_of_wrong_candidate_is_logged_but_never_counted(tmp_path):
    wrong = json.dumps({'assessments':[conflict_row('C0001')]})[:-3] + '}}]'
    right = json.dumps({'assessments':[conflict_row('C0100')]})
    assert check_pair(tmp_path, [wrong,right])['candidate_id']=='C0100'
    assert json.loads((tmp_path/'pair/recovery-0.json').read_text())['accepted'] is False
    summary = summarize_kg_trial({'revisions':[]}, RequestLedger(tmp_path))
    assert summary['json_recovery_count'] == 0 and summary['response_retry_count'] == 1


def test_repeated_overlap_names_all_fragment_ids_and_changes_the_correction(tmp_path):
    candidate = {'candidate_id': 'C0004', 'requirement_id': 'R0025', 'other_requirement_id': 'R0104'}
    payload = {'candidate': candidate, 'requirements': [
        {'id': 'R0025', 'text': '6 to 12 km costs 4; 12 to 22 km costs 5.'},
        {'id': 'R0104', 'text': 'Fares: 4 and 5 for the two tiers.'}]}
    scalar = conflict_row(compatible='yes')
    scalar.pop('candidate_id')
    ids = ['R0025.F01', 'R0025.F02']
    row = {'candidate_id': 'C0004', 'comparisons': [
        {'left_id': sid, 'right_id': 'R0104.F01', **scalar} for sid in ids],
        'unmatched_left': [{'fragment_id': sid, 'status': 'no_counterpart', 'reason': 'No tier.'}
                           for sid in ids], 'unmatched_right': []}
    bad = json.dumps({'assessments': [row]})
    good = json.dumps({'assessments': [{**row, 'unmatched_left': []}]})
    llm = JsonLLM([bad, bad, good])
    ledger = RequestLedger(tmp_path)
    result = review_pair(llm, candidate=candidate, payload=payload, purpose='kg_conflict',
        ledger=ledger, max_response_retries=2, output_dir=tmp_path/'pair')
    assert result['verdict'] == 'not_conflict'
    first, second = [json.loads((tmp_path/f'pair/rejection-{i}.json').read_text()) for i in (0, 1)]
    assert {e['fragment_id'] for e in first['field_errors']} == set(ids)
    assert {e['path'] for e in first['field_errors']} == {
        'assessments[0].unmatched_left[0].fragment_id', 'assessments[0].unmatched_left[1].fragment_id'}
    assert second['instruction'] != first['instruction'] and second['duplicate_of'] == '00000-kg_conflict'
    assert second == json.loads(llm.prompts[2].split('\nCorrection request 2:\n')[1])
    assert summarize_kg_trial({'revisions': []}, ledger)['duplicate_response_count'] == 1
    assert len(ledger.entries()) == 3
