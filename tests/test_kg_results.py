import json
import hashlib
import signal
import sys
import pytest
from kg.requests import RequestLedger
from kg.results import summarize_kg_trial, read_kg_result, feedback_policy_for_result
from test_kg_controller import trial, responses
from test_repair import GOOD


def test_kg_usage_unknown_and_no_double_count(tmp_path):
    ledger=RequestLedger(tmp_path)
    for i,purpose in enumerate(('domain_generation','code_generation','kg_link','prd_edit','prd_verify')):
        ledger.event(str(i),purpose=purpose,status='started',usage=None,retry=0)
        if i!=4:
            ledger.event(str(i),status='complete',usage={'input_tokens':10,'output_tokens':5,'reasoning_tokens':1},llm_seconds=2)
    summary=summarize_kg_trial({'revisions':[]},ledger)
    assert summary['model_request_count']==5
    assert summary['input_tokens'] is None and summary['input_tokens_known']==40
    assert summary['token_usage_missing_requests']==1
    assert summary['modeling_request_count']==1 and summary['code_request_count']==1
    assert summary['kg_request_count']==1 and summary['prd_verify_request_count']==1


def test_score_and_counts_match_active_bundle(tmp_path,tiny_benchmark):
    prd=(tiny_benchmark/'44/vanilla_PRD.md').read_text()
    _,run,state=trial(tmp_path,tiny_benchmark,responses(prd))
    row=read_kg_result(run,benchmark_dir=tiny_benchmark/'44')
    assert row['status']=='passed' and row['passed']==1
    assert row['repairs_used']==row['prd_repairs_used']==1
    assert row['prd_revision_count']==2
    assert row['mapping_review_coverage']==1 and row['diagnosis_status']=='complete'
    assert row['prd_repair_acceptance_rate']==1 and row['pass_rate_improvement_pp']==100


def test_no_edit_and_invalid_json_are_excluded_from_proposal_denominator(tmp_path):
    ledger=RequestLedger(tmp_path)
    for i, (proposed, accepted) in enumerate([(False,False),(True,False),(True,True)]):
        ledger.event(str(i), purpose='prd_edit', status='complete',
                     prd_edit_proposal=proposed, prd_edit_accepted=accepted)
    ledger.event('3', purpose='prd_edit', status='format_error')
    row=summarize_kg_trial({'revisions':[]}, ledger)
    assert row['prd_edit_request_count']==4 and row['prd_edit_proposal_count']==2
    assert row['prd_edit_accepted_count']==1 and row['prd_repair_acceptance_rate']==0.5
    assert row['mapping_review_coverage'] is None and row['unresolved_count'] is None
    legacy=summarize_kg_trial({'feedback_policy':'kg-prd-repair-v10','revisions':[]},ledger)
    assert 'unresolved_count' not in legacy and 'json_recovery_count' not in legacy


@pytest.mark.parametrize('file',['PRD.md','requirements.json','generation/src/calculator.py','generation/result.json'])
def test_mismatched_bundle_is_integrity_error(tmp_path,tiny_benchmark,file):
    _,run,state=trial(tmp_path,tiny_benchmark,[GOOD])
    path=run/'revisions/000'/file
    path.write_text(path.read_text()+'\nCHANGED')
    row=read_kg_result(run,benchmark_dir=tiny_benchmark/'44')
    assert row['status']=='integrity_error' and row['passed'] is None


def test_legacy_three_is_not_kg():
    assert feedback_policy_for_result({'feedback_level':3}) != feedback_policy_for_result(
        {'feedback_level':3,'feedback_policy':'kg-prd-repair-v1'})


def test_failed_call_costs_are_preserved(tmp_path):
    ledger=RequestLedger(tmp_path)
    ledger.event('0',purpose='kg_link',status='api_error',retry=0,usage=None,llm_seconds=3)
    summary=summarize_kg_trial({'revisions':[]},ledger)
    assert summary['model_request_count']==1
    assert summary['input_tokens'] is None and summary['kg_seconds']==3


def test_conflict_cost_is_counted_once_with_incomplete_usage(tmp_path):
    ledger = RequestLedger(tmp_path)
    ledger.event('0', purpose='kg_link', status='complete', retry=0,
                 usage={'input_tokens': 10, 'output_tokens': 5, 'reasoning_tokens': 0}, llm_seconds=2)
    ledger.event('1', purpose='kg_conflict', status='format_error', retry=0,
                 usage={'input_tokens': 20, 'output_tokens': 7, 'reasoning_tokens': 0}, llm_seconds=3)
    ledger.event('2', purpose='kg_conflict', status='started', retry=1, usage=None)
    summary = summarize_kg_trial({'revisions': []}, ledger)
    assert summary['model_request_count'] == summary['kg_request_count'] == 3
    assert summary['kg_link_request_count'] == 1 and summary['kg_conflict_request_count'] == 2
    assert summary['kg_seconds'] == 5 and summary['kg_conflict_seconds'] == 3
    assert summary['input_tokens'] is None and summary['input_tokens_known'] == 30
    assert summary['stage_usage']['kg_conflict']['input_tokens_known'] == 20
    assert summary['stage_usage']['kg_conflict']['token_usage_missing_requests'] == 1


@pytest.mark.parametrize('historical_policy', [f'kg-prd-repair-v{i}' for i in range(1, 19)])
def test_historical_result_is_readable_but_cannot_be_reused(tmp_path,tiny_benchmark,monkeypatch,historical_policy):
    import generate
    from repair import evaluation
    name = 'fixture/historical/44-vanilla-direct-iter-0'
    _,run,state = trial(tmp_path,tiny_benchmark,[GOOD],name=name)
    monkeypatch.setattr(generate,'OUTDIR_BASE',str(tmp_path))
    monkeypatch.setattr(generate,'MODELS',{'fixture':('test','unused')})
    monkeypatch.setattr(signal,'signal',lambda *args: None)
    monkeypatch.setattr(sys,'argv',['generate.py','fixture','44','vanilla','1','historical',
                                  '--feedback-level','3','--max-repairs','1'])
    generate.main()  # An otherwise identical current-policy result is reusable.
    # Represent a valid stored v1 bundle: only outer protocol metadata differs;
    # the immutable PRD/code/evaluation bundle and its hashes remain unchanged.
    result = json.loads((run/'result.json').read_text())
    for value in (state, result):
        value['feedback_policy'] = value['repair_policy'] = historical_policy
    state['identity']['feedback_policy'] = historical_policy
    (run/'result.json').write_text(json.dumps(result))
    state['result_hash'] = hashlib.sha256((run/'result.json').read_bytes()).hexdigest()
    (run/'run.json').write_text(json.dumps(state))
    before = {str(p.relative_to(run)): p.read_bytes() for p in run.rglob('*') if p.is_file()}
    row = evaluation.managed_result(run)
    assert row['status'] == 'passed' and row['passed'] == 1
    assert row['feedback_policy'] == historical_policy
    with pytest.raises(RuntimeError,match='differs from this request'):
        generate.main()
    after = {str(p.relative_to(run)): p.read_bytes() for p in run.rglob('*') if p.is_file()}
    assert before == after
