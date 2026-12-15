"""Regression tests for Level 3 evidence, retry handling and coverage."""
import json

import pytest

from kg.editing import build_edit_context, propose_prd_revision
from kg.graph import build_graph
from kg.pair_protocol import AssessmentFormatError, validate_assessment
from kg.ranking import diagnose
from kg.requests import RequestLedger, infer_conflicts
from kg.results import summarize_kg_trial
from kg.schema import Structure
from kg.sources import index_prd
from test_kg_editing import edit_fixture
from test_kg_requests import JsonLLM
from test_kg_structured_assessment import conflict_row, mapping_row


def test_unneeded_scope_is_conditional():
    row=conflict_row(overlap='not_applicable',compatible='not_applicable')
    case={'candidate_id':'C0001'}
    for same in ('yes','uncertain'):
        row['same_subject_property']=same
        with pytest.raises(AssessmentFormatError) as error:
            validate_assessment({'assessments':[row]},case,'kg_conflict')
        assert error.value.field_errors[0]['path']=='assessments[0].scope_overlap'
        assert error.value.field_errors[0]['actual']=='not_applicable'
    row['same_subject_property']='no'
    verdict=validate_assessment({'assessments':[row]},case,'kg_conflict')
    assert verdict['verdict']=='not_conflict' and not verdict['value_comparison_used']


def test_errors_locate_the_operation_and_bad_value():
    row=mapping_row()
    row['code_job']['operation']='estimate'
    with pytest.raises(AssessmentFormatError) as error:
        validate_assessment({'assessments':[row]},{'candidate_id':'M0001'},'kg_link')
    field=error.value.field_errors[0]
    assert field['path']=='assessments[0].code_job.operation' and field['actual']=='estimate'
    assert 'compute' in field['repair']


def run_editor(tmp_path, replies, retries):
    doc,registry,diag,_=edit_fixture(tmp_path)
    ctx=build_edit_context(document=doc,registry=registry,diagnostic=diag,
        validation={'passed':0,'total':1,'items':{}},history=[],artifacts={})
    ledger=RequestLedger(tmp_path/'trial')
    llm=JsonLLM(replies)
    result=propose_prd_revision(llm,context=ctx,document=doc,registry=registry,diagnostic=diag,
        seen_prd_hashes={doc.sha256},ledger=ledger,max_response_retries=retries,output_dir=tmp_path/'edits')
    return result,llm,ledger,summarize_kg_trial({'revisions':[]},ledger)


def check(verdict='supported'):
    return json.dumps({'checks':[{'index':0,'verdict':verdict,'change_kind':'clarification',
                    'supporting_ids':['E0002'],'checked_conflicts':[],'consistent':True,
                    'reason':'The specified two integer sum is made explicit.'}]})


@pytest.mark.parametrize('ending',['\n','\r\n'])
def test_exactly_one_line_end_is_recorded_and_still_verified(tmp_path,ending):
    *_,proposal=edit_fixture(tmp_path)
    edit=proposal['edits'][0]
    edit['new_text']+=ending
    result,_,ledger,stats=run_editor(tmp_path,[json.dumps(proposal),check()],0)
    assert result.accepted and stats['prd_verify_request_count']==1
    assert result.edits[0]['new_text']=='Add the two integers and return their sum.'
    assert stats['prd_normalized_count']==1 and stats['grounding_rejection_count']==0
    assert json.loads((tmp_path/'edits/proposal-0.json').read_text())==proposal
    audit=json.loads((tmp_path/'edits/normalization-0.json').read_text())
    assert audit[0]['target_id']==edit['target_id'] and audit[0]['removed']==ending


def test_normalization_does_not_bypass_verifier(tmp_path):
    *_,proposal=edit_fixture(tmp_path)
    proposal['edits'][0]['new_text']+='\n'
    result,_,_,stats=run_editor(tmp_path,[json.dumps(proposal),check('uncertain')],0)
    assert not result.accepted and stats['grounding_rejection_count']==1
    assert stats['prd_semantic_rejection_count']==1 and stats['prd_format_rejection_count']==0


def test_repeat_reformatted_json_reports_exact_error_and_does_not_consume_repair(tmp_path):
    *_,bad=edit_fixture(tmp_path)
    bad['edits'][0]['new_text']+='\n\n'
    result,llm,ledger,stats=run_editor(tmp_path,[json.dumps(bad),json.dumps(bad,indent=4,sort_keys=True),
                                               json.dumps(bad)],2)
    assert not result.accepted and result.status=='response_retry_limit'
    assert result.reason=='prd_format_attempts_exhausted'
    assert stats['grounding_rejection_count']==0 and stats['prd_format_rejection_count']==3
    assert stats['prd_edit_proposal_count']==0 and stats['prd_repair_acceptance_rate'] is None
    assert stats['prd_duplicate_count']==2 and stats['prd_verify_request_count']==0
    assert 'duplicate_of' in llm.prompts[2] and 'trailing' in llm.prompts[2]
    assert ledger.entries()[1]['duplicate_of']==ledger.entries()[0]['request_id']


def test_repeated_rejected_evidence_does_not_get_another_verification(tmp_path):
    *_,p=edit_fixture(tmp_path)
    original=json.dumps(p)
    p['edits'][0]['new_text']+='\r\n'
    result,llm,ledger,stats=run_editor(tmp_path,[original,check('unsupported'),
                                 json.dumps(p,sort_keys=True),'{"status":"no_supported_edit"}'],2)
    assert not result.accepted
    assert stats['prd_verify_request_count']==1 and stats['prd_duplicate_count']==1
    assert 'duplicate_of' in llm.prompts[-1] and stats['grounding_rejection_count']==1


def test_unselected_target_and_unknown_evidence_have_separate_counts(tmp_path):
    *_,proposal=edit_fixture(tmp_path)
    proposal['edits'][0]['target_id']='R9999'
    wrong=json.dumps(proposal)
    proposal['edits'][0]['citations']=[{'evidence_id':'E9999','claim':'unknown'}]
    result,_,_,stats=run_editor(tmp_path,[wrong,json.dumps(proposal)],1)
    assert not result.accepted and stats['prd_policy_rejection_count']==1
    assert stats['prd_citation_rejection_count']==stats['grounding_rejection_count']==1
    assert stats['prd_format_rejection_count']==0


def test_module_specific_candidates_cover_missing_functionality_and_respect_blocks():
    doc=index_prd('Overall.\n\nRoutes.\n\nFares.\n\nDifferent fare.',revision_id=0)
    a,b,c,d=doc.items
    names=['path.search','fare.cost']
    structure=Structure({s:{'module':s.split('.')[0],'text':'pass','kind':'function'} for s in names},[],
        {m:{'test_ids':['test:'+m],'targets':[names[int(m=='3')]],'resolved':True} for m in '123'},[],'hash')
    links=[{'kind':'implements','concept':r+sid,'requirement_id':r,'symbol_id':sid,
            'prd_quote':doc.items[r]['text'],'code_quote':'pass'}
           for r,sid in [(a,names[0]),(a,names[1]),(b,names[0]),(c,names[1])]]
    links.append({'kind':'conflict','requirement_id':c,'other_requirement_id':d,
                  'prd_quote':'Fares.','other_quote':'Different fare.'})
    results={'source_hash':'hash','items':{m:{'status':'fail','cases':[{'status':'fail'}]} for m in '123'}}
    graph=build_graph(doc,structure,'',links)
    current=diagnose(graph,results,top_k=1)
    assert set(current.selected)=={a,b,c} and current.conflict_partners==[d]
    assert current.rows[c]['rank']==3 and current.rows[c]['module_leads']==['fare']
    assert diagnose(graph,results,top_k=1,by_module=False).selected==[a]
    graph.review={'unresolved_candidates':[{'candidate_id':'X','requirement_id':c}]}
    blocked=diagnose(graph,results,top_k=1)
    assert c in blocked.withheld_targets and c not in blocked.selected and d not in blocked.conflict_partners


def test_recheck_only_explicit_alternatives(tmp_path):
    doc=index_prd('Use linear search instead of binary search.\n\nUse binary search.',revision_id=0)
    first=conflict_row(overlap='not_applicable',compatible='not_applicable')
    first['same_subject_property']='no'
    second=conflict_row()
    for row in (first,second):
        row['left']['value']='linear search'
        row['right']['value']='binary search'
    llm=JsonLLM([json.dumps({'assessments':[row]}) for row in (first,second)])
    root=tmp_path/'review'
    ledger=RequestLedger(tmp_path)
    review={'unresolved_candidates':[]}
    links=infer_conflicts(llm,document=doc,ledger=ledger,max_response_retries=0,
                          output_dir=root,report=review)
    assert len(links)==1 and len(llm.prompts)==2
    audit=json.loads((root/'C0001/recheck.json').read_text())
    assert audit['first']=='not_conflict' and audit['final']=='conflict'
    assert 'first_verdict' not in llm.prompts[1]
    totals=summarize_kg_trial({'revisions':[{'review':review}]},ledger)
    assert totals['conflict_candidate_count']==totals['conflict_reviewed_count']==1
    assert totals['conflict_recheck_count']==totals['conflict_recheck_positive_count']==1
    assert totals['kg_conflict_request_count']==2


def test_posthoc_separates_implementation_evidence_from_target_overlap():
    from kg.analysis import failure_signals
    results={'items':{'1':{'status':'fail','cases':[{'status':'fail','message':
        "AssertionError\nRun failed - 'Edge' object has no attribute 'weight'"}]},
        '2':{'status':'fail','cases':[{'status':'fail','message':'AssertionError'}]},
        '3':{'status':'fail','cases':[{'status':'fail','message':'AssertionError'}]},
        '4':{'status':'pass','cases':[{'status':'pass'}]}}}
    signals=failure_signals(results, 'Edge(x) # attrs: weight', {'target_metrics':['1','2']})
    assert signals['implementation']==['1'] and signals['target_overlap']==['1','2']
    assert signals['possible_requirement']==['2'] and signals['unknown']==['3']
    signals=failure_signals(results, 'Other # no attributes', None)
    assert signals['implementation']==[] and signals['unknown']==['1','2','3']
