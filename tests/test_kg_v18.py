"""Bounded verification, immutable source roles and post-batch observations."""
import json
from copy import deepcopy

import pytest
from kg.evidence import evidence_candidates
from kg.results import summarize_kg_trial
from test_kg_v17 import (storage, band, endpoint, tier_ok, point_ok, abstain,
                         proposal, verify, run)


def material(prompt):
    return json.loads(prompt.splitlines()[-1])


def omit(checks, index=0):
    checks=deepcopy(checks)
    checks['checks'][index]['checked_conflicts'].remove('R0002')
    return checks


def test_missing_conflict_rechecks_only_affected_item_and_keeps_local_indices(storage,tmp_path):
    batch=proposal(storage[0],[band(),endpoint()])
    ok=verify(tier_ok,point_ok)
    result,prompts,ledger=run(storage,tmp_path,[batch,ok,omit(ok,1),verify(point_ok)])
    assert result.accepted and len(result.edits)==2
    focus=material(prompts[3])
    assert [e['target_id'] for e in focus['edits']]==['R0003']
    assert focus['recheck'][0]['missing_conflicts']==['R0002']
    assert {c['requirement_id'] for c in focus['conflicts_to_check']}==set(point_ok[2])
    assert material(prompts[2])['proposed_prd']==focus['proposed_prd']==result.document.text
    assert 'target_metrics' not in prompts[3] and 'validation' not in prompts[3]
    stats=summarize_kg_trial({'revisions':[]},ledger)
    assert stats['prd_verify_request_count']==3 and stats['prd_verify_recheck_count']==1
    assert stats['model_request_count']==4 and stats['input_tokens']==40
    assert ledger.entries()[0]['prd_item_reviews'][1]['consistency_recheck']=='passed'


def test_substantive_numeric_diff_is_shown_without_overruling_model(storage,tmp_path):
    batch=proposal(storage[0],[band()])
    wrong=verify(tier_ok)
    wrong['checks'][0]['change_kind']='no_change'
    result,prompts,_=run(storage,tmp_path,[batch,wrong,verify(tier_ok)])
    assert result.accepted and len(prompts)==3
    change=material(prompts[1])['changes'][0]
    assert change['before']==storage[0].items['R0001']['text']
    assert change['after']==band()['new_text']
    assert change['removed']==['19'] and change['added']==['16']
    assert material(prompts[-1])['recheck'][0]['change_kind']=='no_change'


@pytest.mark.parametrize('case',['no_change','omitted','uncertain','declined','inconsistent','foreign','invalid_json'])
def test_never_resamples_a_denial_or_fills_missing_fields(storage,tmp_path,case):
    ok=verify(point_ok)
    batch=proposal(storage[0],[endpoint()])
    reply=omit(ok)
    check=reply['checks'][0]
    if case=='no_change':
        check.update(change_kind='no_change',checked_conflicts=list(point_ok[2]))
    if case=='foreign':
        check['checked_conflicts'].append('R8888')
    if case in ('uncertain','declined'):
        check['verdict']='uncertain' if case=='uncertain' else 'unsupported'
    if case=='inconsistent':
        check['consistent']=False
    result,prompts,ledger=run(storage,tmp_path,[batch,reply,{} if case=='invalid_json' else reply])
    assert not result.accepted and not (tmp_path/'trial/attempt/prd.diff').exists()
    assert len(prompts)==(3 if case in ('no_change','omitted','invalid_json') else 2)
    assert len(ledger.entries())==len(prompts)


def test_final_subset_gets_its_own_document_and_one_check_only(storage,tmp_path):
    batch=proposal(storage[0],[band(),endpoint()])
    ok=verify(tier_ok,point_ok)
    decision,prompts,ledger=run(storage,tmp_path,[batch,ok,verify(tier_ok,abstain),verify(tier_ok)])
    assert decision.accepted and [e['target_id'] for e in decision.edits]==['R0001']
    doc=material(prompts[-1])
    assert doc['proposed_prd']==decision.document.text and 'charge 2 usd' in doc['proposed_prd']
    assert 'charge 4 usd' not in doc['proposed_prd'] and len(doc['edits'])==1
    assert decision.document.revision_id==1
    assert summarize_kg_trial({'revisions':[]},ledger)['prd_verify_subset_count']==1
    rows=ledger.entries()[0]['prd_item_reviews']
    assert rows[0]['subset']=='passed' and not rows[1]['accepted']


def test_subset_with_missing_ids_is_not_retried_or_applied(storage,tmp_path):
    batch=proposal(storage[0],[band(),endpoint()])
    replies=[batch,verify(tier_ok,point_ok),verify(abstain,point_ok),omit(verify(point_ok))]
    result,prompts,ledger=run(storage,tmp_path,replies)
    assert not result.accepted and len(prompts)==4
    assert all(not row['accepted'] for row in ledger.entries()[0]['prd_item_reviews'])


def test_role_index_does_not_add_citations_or_select_new_targets(storage):
    context=storage[3]
    before=deepcopy(context)
    hints=evidence_candidates(context)
    roles=hints['R0003']['roles']
    assert roles['conditions']==['E0002'] and 'E0004' in roles['values']
    assert 'E0003' not in roles['values']
    assert set(roles['opponents'])=={'R0001','R0002','R0004'}
    assert set(hints)<=set(context['selected_items']) and before==context


def fares(*observations):
    cases=[dict(metric='6.1',distance=d,expected=e,actual=a,passed=e==a) for d,e,a in observations]
    return dict(status='complete',cases=cases,total=len(cases),passed=sum(c['passed'] for c in cases))


def test_fare_rates_use_paired_cases_not_net_score_or_row_order():
    from kg.analysis import fare_metrics
    initial=fares((1000,3,3),(2000,4,2),(3000,5,2))
    after=fares((2000,4,4),(3000,5,2),(1000,3,4))
    result=fare_metrics(initial,after)
    assert result['pass_rate']==pytest.approx(1/3)
    assert result['fixed']==1 and result['regressed']==1
    assert result['fix_rate']==0.5 and result['regression_rate']==1
    assert result['gained']==[('6.1',2000)] and result['lost']==[('6.1',1000)]
    assert fare_metrics(None,initial)['fix_rate'] is None
    assert fare_metrics(fares((1,3,3)),fares((1,3,4)))['fix_rate'] is None
    assert fare_metrics(fares((1,3,1)),fares((1,3,4)))['regression_rate'] is None
    assert fare_metrics(initial,fares((1,3,2)))['fix_rate'] is None
    assert fare_metrics(initial,dict(status='timeout'))['pass_rate'] is None


def test_consistency_uses_only_explicit_revised_claims_and_observed_outputs():
    from kg.analysis import requirement_code_alignment
    items={'A':{'text':'   - 12 kilometers (12000 meters) calculated as 5 yuan (entering 12-22 kilometers tier)'},
           'B':{'text':'- 6 kilometers calculated as 3 yuan (entering 6-12 kilometers tier)'},
           'C':{'text':'- 32 kilometers (30000 meters) calculated as 6 yuan'},
           'D':{'text':'- 6-12 kilometers (4 yuan)'},
           'E':{'text':'- 9 kilometers calculated as 4 yuan'},
           'F':{'text':'- 22 kilometers calculated as 5 yuan'}}
    before=fares((12000,5,4),(6000,4,4))
    after=fares((12000,5,4),(6000,4,3),(32000,6,6),(9000,4,None))
    result=requirement_code_alignment(items,list(items),before,after)
    assert (result['matched'],result['measured'],result['rate'])==(1,2,.5)
    # The PRD and the benchmark can disagree. The test expectation cannot replace the PRD.
    assert result['observations']['B']['matches'] and result['observations']['B']['initial_actual']==4
    assert result['observations']['A']['required']==5 and not result['observations']['A']['matches']
    assert set(result['unmeasured'])=={'C','D','E','F'}
    assert requirement_code_alignment(items,['F'],None,None)['rate'] is None
    assert requirement_code_alignment(items,[],before,after)['rate'] is None
    items['G']={'text':'- 6 kilometers calculated as 4 yuan'}
    assert requirement_code_alignment(items,['B'],before,after)['rate'] is None


def test_total_score_comparisons_use_independent_denominators():
    from kg.analysis import compare_scores
    def score(*flags):
        return {'items':{str(i):{'status':s,'cases':[{'status':s}]} for i,s in enumerate(flags)}}
    start=score('pass','fail','fail')
    final=score('fail','pass','fail')
    result=compare_scores(start,final)
    assert result['fix_rate']==.5 and result['regression_rate']==1
    assert result['commands_fix_rate']==.5 and result['commands_regression_rate']==1
    assert compare_scores(start,start,baseline=True)['fix_rate'] is None


def test_broken_recheck_is_reported_as_format_error_without_another_call(storage,tmp_path):
    batch=proposal(storage[0],[endpoint()])
    incomplete=omit(verify(point_ok))
    decision,prompts,ledger=run(storage,tmp_path,[batch,incomplete,{}])
    assert not decision.accepted and len(prompts)==3
    row=ledger.entries()[0]['prd_item_reviews'][0]
    assert row['semantic_recheck']=='format_error'
    assert 'format' in row['reason'] and 'checked_conflicts' in row['reason']
    assert '}]}' in prompts[-1].split('Re-examine only')[1].split('{"current_prd"')[0]


def test_multi_item_correction_uses_role_index_without_duplicating_excerpts(storage):
    from kg.editing import _correction
    hints=evidence_candidates(storage[3])
    batch=proposal(storage[0],[band(),endpoint()])
    rows=[dict(index=1,target_id='R0003',reason='example',rejection_kind='citation')]
    prompt=_correction(0,batch,'example',[],'citation',hints=hints,rows=rows)
    info=json.loads(prompt.splitlines()[2])
    assert info['sources_to_recheck']=={'R0003':{'roles':hints['R0003']['roles']}}


def test_multiple_rechecks_use_original_indices_after_permuted_reviews(storage,tmp_path):
    batch=proposal(storage[0],[band(),endpoint()])
    both=verify(tier_ok,point_ok)
    wrong=omit(both,1)
    wrong['checks'][0].update(change_kind='no_change')
    wrong['checks'].reverse()
    reversed_ok=deepcopy(both)
    reversed_ok['checks'].reverse()
    decision,prompts,ledger=run(storage,tmp_path,[batch,wrong,reversed_ok,both])
    assert decision.accepted and len(prompts)==4
    assert [e['target_id'] for e in material(prompts[2])['edits']]==['R0001','R0003']
    assert [row['semantic_recheck_index'] for row in ledger.entries()[0]['prd_item_reviews']]==[0,1]


def test_recheck_cannot_trade_a_missing_conflict_for_a_missing_source(storage,tmp_path):
    batch=proposal(storage[0],[band(),endpoint()])
    complete=verify(tier_ok,point_ok)
    partial=verify(point_ok)
    partial['checks'][0]['supporting_ids']=['E0004']
    result,prompts,ledger=run(storage,tmp_path,[batch,complete,omit(complete,1),partial,verify(tier_ok)])
    assert len(prompts)==5 and result.accepted and [e['target_id'] for e in result.edits]==['R0001']
    assert 'same clause' in prompts[3] and 'both roles' in prompts[3]
    rows=ledger.entries()[0]['prd_item_reviews']
    assert rows[0]['subset']=='passed' and rows[1]['consistency_recheck']=='failed'
    assert 'supporting_ids' in rows[1]['reason'] and not rows[1]['accepted']
    assert material(prompts[-1])['proposed_prd']==result.document.text
