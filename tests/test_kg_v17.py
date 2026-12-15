"""Item-level provenance, joint consistency, and diagnostics isolated from prompting."""
from copy import deepcopy
import json

import pytest

from kg.editing import (VERIFY_RULES, build_edit_context, propose_prd_revision,
                        resolve_edit_citations)
from kg.requests import RequestLedger
from kg.schema import Diagnostic, EvidenceError
from kg.sources import build_registry, index_prd
from kg.support import audit_citations
from test_kg_requests import JsonLLM


@pytest.fixture
def storage(tmp_path):
    # Distinct vocabulary, both directions of value/interval rendering, no subway constants.
    path = tmp_path/'storage.md'
    path.write_text('- Progressive Tier: 1-8 gb (2 usd), 8-19 gb (4 usd)\n'
                    '- Boundary values take the next higher tier:\n'
                    '  - At 8 gb charge 2 usd (entering 8-16 gb)\n'
                    '- Basic Fee: 2 usd for 1-8 gb, 4 usd for 8-16 gb, 9 usd for 16-32 gb\n'
                    '- Set capacity to 16 gb.\n'
                    '- Alerts cost 4 usd for 40-50 gb.\n'
                    '- The alarm should sound.')
    doc=index_prd(path.read_text(),revision_id=0)
    registry=build_registry(path,'',None)
    ids=['R0001','R0003','R0007']
    diag=Diagnostic({r:{'score':1} for r in ids},ids,[],{},[],[],doc.sha256,'code')
    ctx=build_edit_context(document=doc,registry=registry,diagnostic=diag,
        validation={'passed':0,'total':1,'items':{}},history=[],artifacts={})
    ctx['conflict_evidence']=[dict(requirement_id=r,other_requirement_id=s,hop=1)
                              for r,s in [('R0001','R0003'),('R0003','R0002'),('R0003','R0004')]]
    return doc,registry,diag,ctx


def block(num,text,*ids):
    return dict(target_id=f'R{num:04}',op='replace_item',new_text=text,
                citations=[dict(evidence_id=f'E{i:04}',claim=claim) for i,claim in ids])


def band():
    return block(1,'- Progressive Tier: 1-8 gb (2 usd), 8-16 gb (4 usd)',(4,'8-16 gb (4 usd)'))


def endpoint(price=4):
    return block(3,f'  - At 8 gb charge {price} usd (entering 8-16 gb)',
                 (4,'4 usd for 8-16 gb'),(2,'Boundary values take the next higher tier'))


def audit(storage,edit):
    doc,_,_,ctx=storage
    proposal=dict(status='edit',expected_prd_hash=doc.sha256,edits=[edit])
    return audit_citations(resolve_edit_citations(proposal,ctx)['edits'],doc,ctx)[0]


def test_cross_vocabulary_exact_band_eligible_but_only_with_associated_amount(storage):
    assert audit(storage,band())['value_evidence_ids']==['E0004']
    # Endpoint alone and another price from the same schedule cannot prove this pair.
    false=band()
    false['citations']=[dict(evidence_id='E0005',claim='16 gb')]
    with pytest.raises(EvidenceError):
        audit(storage,false)
    for wrong in ['8-16 gb (9 usd)','1-16 gb (4 usd)','8-16 gb (4 yuan)']:
        edit=band()
        edit['new_text']=edit['new_text'].replace('8-16 gb (4 usd)',wrong)
        with pytest.raises(EvidenceError):
            audit(storage,edit)


def test_opposing_parent_can_select_interval_but_cannot_prove_price_alone(storage):
    check=audit(storage,endpoint())
    assert check['condition_evidence_ids']==['E0002']
    assert set(check['opposing_clauses'])=={'R0002','R0004','R0001'}
    assert check['value_evidence_ids']==['E0004']
    for i in [0,1]:
        missing=endpoint()
        missing['citations'].pop(i)
        with pytest.raises(EvidenceError):
            audit(storage,missing)


@pytest.mark.parametrize('wrong',[9,2])
def test_same_document_other_band_does_not_price_endpoint(storage,wrong):
    # Control with a non-disputed parent so this tests the value binding itself.
    storage[3]['conflict_evidence']=storage[3]['conflict_evidence'][0:1]
    bad=endpoint(wrong)
    if wrong==2:
        bad['new_text']=bad['new_text'].replace('charge','pay')
    bad['citations'][0]['claim']=f'{wrong} usd'
    with pytest.raises(EvidenceError):
        audit(storage,bad)


def test_price_swap_cannot_hide_inside_an_unchanged_bag_of_numbers(storage):
    edit=band()
    edit['new_text']='- Progressive Tier: 1-8 gb (4 usd), 8-16 gb (2 usd)'
    with pytest.raises(EvidenceError):
        audit(storage,edit)


def proposal(doc,edits):
    return dict(status='edit',expected_prd_hash=doc.sha256,edits=edits)


def verify(*checks):
    return {'checks':[dict(index=i,verdict=v,change_kind='correction',
                           supporting_ids=ids,checked_conflicts=conflicts,consistent=v=='supported',
                           reason='Checked the scope and all cited rules.')
                       for i,(v,ids,conflicts) in enumerate(checks)]}


tier_ok=('supported',['E0004'],['R0003'])
point_ok=('supported',['E0004','E0002'],['R0001','R0002','R0004'])
abstain=('uncertain',[],[])


def run(storage,tmp_path,replies,retries=0):
    doc,reg,diag,ctx=storage
    llm=JsonLLM([json.dumps(r) for r in replies])
    ledger=RequestLedger(tmp_path/'trial')
    result=propose_prd_revision(llm,context=ctx,document=doc,registry=reg,diagnostic=diag,
        seen_prd_hashes={doc.sha256},ledger=ledger,max_response_retries=retries,
        output_dir=tmp_path/'trial/attempt')
    return result,llm.prompts,ledger


def test_good_item_survives_bad_citation_and_has_separate_group_check(storage,tmp_path):
    one=endpoint()
    one['citations'][0]['evidence_id']='E9999'
    batch=proposal(storage[0],[one,band()])
    decision,prompts,ledger=run(storage,tmp_path,[batch,{'repairs':[]},verify(tier_ok),verify(tier_ok)])
    assert decision.accepted and [e['target_id'] for e in decision.edits]==['R0001']
    assert '8-16 gb (4 usd)' in decision.document.text
    assert 'charge 2 usd' in decision.document.text
    assert len(prompts)==4 and 'E9999' not in prompts[-1]
    assert [r['accepted'] for r in ledger.entries()[0]['prd_item_reviews']]==[False,True]
    from kg.analysis import analyze_proposals
    log={'edits':[{'original':item['new_text'],'modified':storage[0].items[item['target_id']]['text']}
                  for item in batch['edits']]}
    stats=analyze_proposals(tmp_path/'trial',storage[0].items,log)
    assert (stats['exact_accepted'],stats['exact_rejected'])==(1,1)
    assert stats['rows'][0]['rejection_kind']=='citation' and stats['rows'][1]['accepted']


def test_only_semantically_supported_set_is_reverified_and_applied(storage,tmp_path):
    batch=proposal(storage[0],[band(),endpoint()])
    decision,prompts,ledger=run(storage,tmp_path,[batch,verify(abstain,point_ok),verify(point_ok)])
    assert decision.accepted and [e['target_id'] for e in decision.edits]==['R0003']
    assert [r['accepted'] for r in ledger.entries()[0]['prd_item_reviews']]==[False,True]
    assert '8-19 gb' in decision.document.text and 'charge 4 usd' in decision.document.text
    assert '8-16 gb (4 usd)' not in prompts[-1]
    assert 'validation' not in prompts[-1]


def test_inconsistent_subset_stays_unapplied(storage,tmp_path):
    batch=proposal(storage[0],[band(),endpoint()])
    decision,prompts,ledger=run(storage,tmp_path,[batch,verify(abstain,point_ok),verify(abstain)])
    assert not decision.accepted and len(prompts)==3
    assert not any(i['accepted'] for i in ledger.entries()[0]['prd_item_reviews'])
    assert not (tmp_path/'trial/attempt/prd.diff').exists()


def test_stale_or_duplicate_target_cannot_be_salvaged(storage,tmp_path):
    batch=proposal(storage[0],[band(),endpoint()])
    stale=dict(batch,expected_prd_hash='x')
    duplicate=dict(batch,edits=[endpoint(),band(),endpoint()])
    decision,prompts,_=run(storage,tmp_path,[stale,duplicate],1)
    assert not decision.accepted and len(prompts)==2


def test_retry_names_all_rejected_targets_and_individual_deficiencies(storage,tmp_path):
    invalid=endpoint()
    invalid['citations'].pop()
    unchanged=band()
    unchanged['new_text']=storage[0].items['R0001']['text']
    batch=proposal(storage[0],[unchanged,invalid])
    decision,prompts,ledger=run(storage,tmp_path,[batch,{'status':'no_supported_edit'}],1)
    feedback=json.JSONDecoder().raw_decode(prompts[1].split('Correction request 1:\n')[1])[0]
    problems={d['target_id']:d for d in feedback['item_issues']}
    assert 'unchanged' in problems['R0001']['reason'].lower()
    assert 'boundary' in problems['R0003']['guidance'].lower()
    assert not decision.accepted and ledger.entries()[0]['prd_edit_proposal']


def test_missed_locations_separate_evidence_trace_and_ranking(storage):
    from kg.analysis import location_metrics
    doc,_,_,_=storage
    ids=list(doc.items)
    injected={'edits':[dict(original='original',modified=doc.items[r]['text'],target_metrics=metrics)
                       for r,metrics in zip(ids,[[],['a'],['b'],['c'],['d'],['b'],['b']])]}
    ranking={'selected':[ids[6]],'conflict_partners':[],
        'observations':{'a':{'usable':False,'status':'fail'},'b':{'usable':True,'status':'fail'},
                        'c':{'usable':True,'status':'pass'}},
        'conflict_evidence':[{'requirement_id':ids[6],'other_requirement_id':ids[4],'hop':2}],
        'rows':{ids[2]:{'reason':'unlinked_requirement'},ids[5]:{'rank':6}}}
    result=location_metrics(doc.items,doc.items,ranking,injected)
    assert result['editable_misses']==dict(zip(ids[:6],['no_target_metadata','unusable_trace',
            'unlinked_requirement','no_target_failure','read_only_neighbor','outside_selection']))
    assert result['editable_recall']==1/7
    assert location_metrics(doc.items,doc.items,None,injected)['editable_misses'] is None


def test_claim_cannot_pair_a_disjoint_price_with_a_real_interval(storage):
    edit=band()
    edit['citations'][0]['claim']='9 usd for 8-16 gb'
    with pytest.raises(EvidenceError):
        audit(storage,edit)


def test_unrelated_price_band_cannot_be_selected_using_endpoint_alone(storage):
    bad=endpoint()
    bad['citations']=[dict(evidence_id='E0006',claim='4 usd for 40-50 gb'),bad['citations'][1]]
    with pytest.raises(EvidenceError):
        audit(storage,bad)


def test_preserve_group_lineage_after_hiding_unsupported_item(storage,tmp_path):
    rejected=block(7,'- The alarm must sound for 7 minutes.',(7,'The alarm should sound.'))
    batch=proposal(storage[0],[band(),rejected,endpoint()])
    decision,prompts,ledger=run(storage,tmp_path,[batch,{'repairs':[]},verify(tier_ok,point_ok),verify(tier_ok,point_ok)])
    assert decision.accepted and decision.document.revision_id==1
    assert [r['accepted'] for r in ledger.entries()[0]['prd_item_reviews']]==[True,False,True]
    assert '7 minutes' in prompts[1] and all('7 minutes' not in p for p in prompts[2:])
    assert '8-16 gb (4 usd)' in decision.document.text and 'charge 4 usd' in decision.document.text
    assert json.loads((tmp_path/'trial/attempt/decision.json').read_text())['accepted_indices']==[0,2]


def test_confirmation_cannot_lose_verifier_conflict_and_still_apply(storage,tmp_path):
    batch=proposal(storage[0],[band(),endpoint()])
    confirmation=verify(tier_ok,point_ok)
    confirmation['checks'][1]['checked_conflicts']=[]
    missing=verify(point_ok)
    missing['checks'][0]['checked_conflicts']=[]
    decision,prompts,ledger=run(storage,tmp_path,[batch,verify(tier_ok,point_ok),confirmation,
                                                 missing,verify(abstain)])
    assert not decision.accepted
    assert all(not r['accepted'] for r in ledger.entries()[0]['prd_item_reviews'])
    assert not (tmp_path/'trial/attempt/prd.diff').exists()


def test_two_adjacent_tiers_need_an_endpoint_condition_even_when_not_disputed(storage):
    storage[3]['conflict_evidence']=[]
    ambiguous=endpoint()
    ambiguous['citations'].pop()
    with pytest.raises(EvidenceError,match='boundary'):
        audit(storage,ambiguous)


def test_no_price_borrowed_from_an_unrelated_explicit_band(storage):
    wrong=endpoint(9)
    wrong['new_text']='  - At 8 gb charge 9 usd (entering 16-32 gb)'
    wrong['citations'][0]['claim']='9 usd for 16-32 gb'
    with pytest.raises(EvidenceError):
        audit(storage,wrong)
