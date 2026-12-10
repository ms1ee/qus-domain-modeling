import json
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
