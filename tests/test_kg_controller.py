import json
from pathlib import Path
import pytest
import generate
from kg.sources import index_prd
from test_kg_structured_assessment import mapping_row
from test_repair import FakeLLM, GOOD, BAD


def responses(prd, first=BAD, second=GOOD):
    doc=index_prd(prd,revision_id=0)
    rid=next(iter(doc.items))
    link={'links':[{'kind':'implements','requirement_id':rid,'symbol_id':'calculator.add',
                    'concept':'sum'}]}
    edit={'status':'edit','expected_prd_hash':doc.sha256,'edits':[
          {'op':'replace_item','target_id':rid,'new_text':'Add the two integers and return their sum.',
           'citations':doc.items[rid]['citations']}]}
    verify={'checks':[{'index':0,'verdict':'supported','change_kind':'clarification',
                       'supporting_ids':['E0001'],'checked_conflicts':[],'consistent':True,
                       'reason':'Clarifies that adding and returning are the same operation.'}]}
    pair = {'assessments': [mapping_row()]}
    return [first,json.dumps(link),json.dumps(pair),json.dumps(edit),json.dumps(verify),second]


def trial(tmp_path,tiny_benchmark,replies,**kwargs):
    llm=FakeLLM(replies)
    prd=(tiny_benchmark/'44/vanilla_PRD.md').read_text()
    run=tmp_path/kwargs.pop('name','trial')
    state=generate.run_once(llm,'44',prd,kwargs.pop('modeling',False),run,
                            feedback_level=3,max_repairs=kwargs.pop('max_repairs',1),**kwargs)
    return llm,run,state


def two_items(benchmark):
    evaluation=benchmark/'44/evaluation'
    (evaluation/'test_negative.py').write_text('from src.calculator import add\ndef test_negative():\n    assert add(2,3) == -999\n')
    plan=json.loads((evaluation/'detailed_test_plan.json').read_text())
    plan.append({'metric':'2 Negative','type':'unit_test','testcases':[
                 {'test_command':'pytest evaluation/test_negative.py'}]})
    (evaluation/'detailed_test_plan.json').write_text(json.dumps(plan))


def test_l3_repairs_prd_not_previous_code(tmp_path,tiny_benchmark):
    prd=(tiny_benchmark/'44/vanilla_PRD.md').read_text()
    llm,run,state=trial(tmp_path,tiny_benchmark,responses(prd))
    assert state['status']=='passed'
    assert state['prd_repairs_used']==1
    assert state['active_revision']==1
    assert 'Add the two integers' in llm.prompts[-1]
    assert 'return 0' not in llm.prompts[-1]
    assert 'repair limit 0' in llm.prompts[-1]
    assert state['model_request_count']==6
    assert state['kg_request_count']==2 and state['kg_link_request_count']==2
    assert state['kg_conflict_request_count']==0  # Single PRD item: no conflict pair.
    assert state['code_request_count']==2
    assert state['diagnosis_status']=='complete' and state['diagnosis_revision']==0
    assert state['conflict_review_coverage'] is None and state['mapping_review_coverage']==1
    assert state['traceable_metric_ratio']==1 and state['unresolved_count']==0
    assert state['prd_edit_proposal_count']==1 and state['prd_repair_acceptance_rate']==1
    assert state['pass_rate_improvement_pp']==100
    assert json.loads((run/'active.json').read_text())['revision_id']==1


def test_modeling_regenerates_once_per_prd_version(tmp_path,tiny_benchmark):
    prd=(tiny_benchmark/'44/vanilla_PRD.md').read_text()
    replies=responses(prd)
    replies.insert(0,'{"entities":["FirstDomain"]}')
    replies.insert(-1,'{"entities":["NewDomain"]}')
    llm,run,state=trial(tmp_path,tiny_benchmark,replies,modeling=True)
    assert state['status']=='passed'
    assert state['modeling_request_count']==2
    assert 'NewDomain' in llm.prompts[-1] and 'FirstDomain' not in llm.prompts[-1]


def test_rollback_restores_complete_bundle(tmp_path,tiny_benchmark):
    two_items(tiny_benchmark)
    prd=(tiny_benchmark/'44/vanilla_PRD.md').read_text()
    llm,run,state=trial(tmp_path,tiny_benchmark,responses(prd,GOOD,BAD))
    assert state['status']=='repair_limit'
    assert state['latest_candidate_passed']==0
    assert state['final_passed']==1 and state['best_passed']==1
    assert state['active_revision']==0 and state['rollback_count']==1
    assert state['pass_rate_improvement_pp']==0 and state['candidate_pass_rate_change_pp']==-50
    active=json.loads((run/'active.json').read_text())
    assert (run/active['path']/'PRD.md').read_text()==prd
    assert 'a+b' in (run/active['path']/'generation/src/calculator.py').read_text()


def test_equal_score_promotes_complete_bundle(tmp_path,tiny_benchmark):
    two_items(tiny_benchmark)
    prd=(tiny_benchmark/'44/vanilla_PRD.md').read_text()
    _,run,state=trial(tmp_path,tiny_benchmark,responses(prd,GOOD,GOOD))
    assert state['active_revision']==1
    assert state['rollback_count']==0


@pytest.mark.parametrize('first,budget,status',[(GOOD,10,'passed'),(BAD,0,'repair_limit')])
def test_all_pass_and_zero_budget_skip_diagnosis(tmp_path,tiny_benchmark,first,budget,status):
    llm,run,state=trial(tmp_path,tiny_benchmark,[first],max_repairs=budget)
    assert state['status']==status
    assert len(llm.prompts)==1 and state['kg_request_count']==0


def test_insufficient_evidence_stops_normally(tmp_path,tiny_benchmark):
    llm,run,state=trial(tmp_path,tiny_benchmark,[BAD,'{"links":[]}'])
    assert state['status']=='no_supported_prd_repair'
    assert state['final_passed']==0
    assert len(llm.prompts)==2


def test_candidate_format_exhaustion_preserves_active_result(tmp_path,tiny_benchmark):
    prd=(tiny_benchmark/'44/vanilla_PRD.md').read_text()
    llm,run,state=trial(tmp_path,tiny_benchmark,responses(prd,second=''),max_response_retries=0)
    assert state['status']=='response_retry_limit'
    assert state['active_revision']==0 and state['final_passed']==0


def test_initial_format_exhaustion_is_unmeasured(tmp_path,tiny_benchmark):
    llm,run,state=trial(tmp_path,tiny_benchmark,[''],max_response_retries=0)
    assert state['status']=='response_retry_limit' and state['final_passed'] is None
    assert not (run/'active.json').exists()


def test_trial_history_isolation(tmp_path,tiny_benchmark):
    prd=(tiny_benchmark/'44/vanilla_PRD.md').read_text()
    trial(tmp_path,tiny_benchmark,responses(prd),name='first')
    llm,run,state=trial(tmp_path,tiny_benchmark,[GOOD],name='second')
    assert 'Add the two integers' not in llm.prompts[0]
    assert state['prd_repairs_used']==0


def test_modeling_format_retry_keeps_same_domain(tmp_path,tiny_benchmark):
    llm,run,state=trial(tmp_path,tiny_benchmark,['{"classes":["OnlyDomain"]}','',GOOD],modeling=True)
    assert state['status']=='passed'
    assert state['modeling_request_count']==1 and state['code_request_count']==2


def test_internal_kg_error_is_not_labeled_api_failure(tmp_path,tiny_benchmark,monkeypatch):
    import kg.controller
    def broken(*a,**kw):
        raise ValueError('invalid graph implementation')
    monkeypatch.setattr(kg.controller,'extract_structure',broken)
    _,run,state=trial(tmp_path,tiny_benchmark,[BAD])
    assert state['status']=='kg_error'


def test_budget_and_one_representative_per_prd(tmp_path,tiny_benchmark):
    from kg.editing import EDIT_RULES, VERIFY_RULES
    from kg.requests import LINK_RULES, MAPPING_RULES
    class BudgetLLM(FakeLLM):
        def __init__(self):
            super().__init__([])
            self.edits=0
        def chat(self,prompt):
            self.prompts.append(prompt)
            if prompt.startswith(LINK_RULES):
                data=json.JSONDecoder().raw_decode(prompt[len(LINK_RULES):])[0]
                req=data['requirements'][0]
                value=json.dumps({'links':[{'kind':'implements','requirement_id':req['id'],
                    'symbol_id':'calculator.add','concept':'addition'}]})
            elif prompt.startswith(MAPPING_RULES):
                data=json.loads(prompt.split('\nInput JSON:\n')[1])
                value=json.dumps({'assessments':[mapping_row(data['candidate']['candidate_id'])]})
            elif prompt.startswith(EDIT_RULES):
                data=json.JSONDecoder().raw_decode(prompt[len(EDIT_RULES):])[0]
                req=next(iter(data['selected_items'].values()))
                self.edits+=1
                value=json.dumps({'status':'edit','expected_prd_hash':data['expected_prd_hash'],'edits':[
                    {'op':'replace_item','target_id':req['id'],
                     'new_text':prd+f' Explicitly apply example {self.edits}: add({self.edits}, 0) returns {self.edits}.',
                     'citations':[{'evidence_id':data['root_authorities'][0]['excerpts'][0]['evidence_id'],
                                   'claim':'The given zero example is explicit.'}]}]})
            elif prompt.startswith(VERIFY_RULES):
                value=json.dumps({'checks':[{'index':0,'verdict':'supported','change_kind':'clarification',
                    'supporting_ids':['E0001'],'checked_conflicts':[],'consistent':True,
                    'reason':'Emphasizes one explicitly supplied boundary example.'}]})
            else:
                value=BAD
            return value,{'response_complete':True,'input_tokens':10,'output_tokens':5,'reasoning_tokens':0}
    llm=BudgetLLM()
    prd=(tiny_benchmark/'44/vanilla_PRD.md').read_text()
    prd+=' Examples: '+ '; '.join(f'add({i}, 0) returns {i}' for i in range(1,11))+'.'
    state=generate.run_once(llm,'44',prd,False,tmp_path/'budget',feedback_level=3,max_repairs=10)
    assert state['status']=='repair_limit'
    assert state['prd_repairs_used']==10 and state['prd_revision_count']==11
    assert state['code_request_count']==state['evaluation_count']==11
    assert state['model_request_count']==51
    assert state['mapping_candidate_count']==state['mapping_reviewed_count']==10
    assert len({r['prd_hash'] for r in state['revisions']})==11


def test_unresolved_conflict_blocks_edits_even_if_both_requirements_are_ranked(tmp_path,tiny_benchmark):
    (tiny_benchmark/'44/vanilla_PRD.md').write_text('Add two integers.\n\nAdd two integers and return 5.')
    link=responses((tiny_benchmark/'44/vanilla_PRD.md').read_text())[1]
    _,run,state=trial(tmp_path,tiny_benchmark,
        [BAD,link, '{"assessments":[]}',json.dumps({'assessments':[mapping_row()]}),
         json.dumps({'assessments':[mapping_row('M0002')]})], max_response_retries=0)
    assert state['status']=='no_supported_prd_repair' and state['stop_reason']=='unresolved_edit_targets'
    assert state['diagnosis_status']=='partial' and state['unresolved_count']==1
    assert state['conflict_review_coverage']==0 and state['mapping_review_coverage']==1
    assert state['prd_repairs_used']==0 and state['active_revision']==0
    assert state['prd_edit_request_count']==0 and state['pass_rate_improvement_pp'] is None
    assert state['prd_repair_acceptance_rate'] is None
    root=run/'revisions/000/kg'
    assert json.loads((root/'graph.json').read_text())['review']['status']=='partial'
    ranking=json.loads((root/'ranking.json').read_text())
    assert not ranking['selected'] and len(ranking['withheld_targets'])==2


def test_partial_review_still_allows_grounded_independent_edit(tmp_path,tiny_benchmark):
    prd='Add two integers.\n\nAdd two integers and return their sum.'
    (tiny_benchmark/'44/vanilla_PRD.md').write_text(prd)
    replies=responses(prd)
    from test_kg_structured_assessment import conflict_row
    replies.insert(2,json.dumps({'assessments':[conflict_row(compatible='yes')]}))
    replies.insert(4,'bad mapping')
    _,run,state=trial(tmp_path,tiny_benchmark,replies,max_response_retries=0)
    assert state['status']=='passed' and state['diagnosis_status']=='partial'
    assert state['mapping_review_coverage']==state['mapping_unresolved_rate']==0.5
    assert state['prd_repairs_used']==1 and state['prd_verify_request_count']==1
    feedback=json.loads((run/'revisions/000/kg/feedback.json').read_text())
    assert list(feedback['selected_items'])==['R0001']
    assert {p['requirement_id'] for p in feedback['paths']}=={'R0001'}
