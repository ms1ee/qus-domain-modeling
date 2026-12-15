"""Full and affected regeneration use the same evaluator and disjoint version bundles."""
from copy import deepcopy
import json
from pathlib import Path
import pytest
import generate
from artifacts import snapshot_hashes
from kg.results import read_kg_result, summarize_kg_trial
from test_kg_controller import trial, responses
from test_kg_replay import replay
from test_repair import GOOD, BAD, FakeLLM
from test_kg_v17 import (storage, band, endpoint, tier_ok, point_ok, abstain,
                         proposal, verify, run)
from test_batch import batch_repo, execute, CODE
from conftest import completion


def read(path):
    return json.loads(path.read_text())


def test_affected_scope_is_recorded_by_cli_and_summaries(batch_repo,endpoint):
    repo,env=batch_repo
    with endpoint([(200,completion(CODE))]) as (url,requests):
        env['LMSTUDIO_API_BASE']=url
        result=execute(repo,env,'--models','Qwen3-Coder-30B','--projects','44','--pipeline','direct',
                       '--feedback-level','3','--regeneration-scope','affected','--iters','1')
    assert result.returncode==0,result.stdout+result.stderr
    batch=repo/'output/batches/fixture'
    assert read(batch/'manifest.json')['regeneration_scope']=='affected'
    assert read(batch/'summary.json')[0]['regeneration_scope']=='affected'
    assert read(batch/'analysis/metrics.json')[0]['identity']['regeneration_scope']=='affected'
    assert len(requests)==1


def test_explicit_scope_invalid_outside_level_three(tmp_path,tiny_benchmark):
    llm=FakeLLM([GOOD])
    with pytest.raises(ValueError,match='scope'):
        generate.run_once(llm,'44','Add',False,tmp_path/'out',feedback_level=2,regeneration_scope='full')
    assert not llm.prompts


def partial_replies(prd):
    start=BAD+'\n<file path="src/unrelated.py">\nKEEP=42\n</file>'
    return responses(prd,first=start)


def test_affected_rejects_whole_response_then_preserves_other_code_and_data(tmp_path,tiny_benchmark):
    replies=partial_replies((tiny_benchmark/'44/vanilla_PRD.md').read_text())
    replies.insert(-1,GOOD+'\n<file path="src/unrelated.py">KEEP=0</file>')
    llm,root,state=trial(tmp_path,tiny_benchmark,replies,regeneration_scope='affected',max_response_retries=1)
    assert state['status']=='passed' and state['model_request_count']==7
    first=root/'revisions/000/generation/src'
    gen=root/'revisions/001/generation'
    assert snapshot_hashes(first)==snapshot_hashes(gen/'rounds/000/src')
    assert (gen/'src/unrelated.py').read_bytes()==(first/'unrelated.py').read_bytes()
    assert (gen/'src/subway_data.json').read_bytes()==(tiny_benchmark/'44/src/subway_data.json').read_bytes()
    assert read(gen/'run.json')['evaluation_count']==1
    assert read(gen/'inputs.json')['regeneration']['files']==['src/calculator.py']
    for prompt in llm.prompts[-2:]:
        assert all(s in prompt for s in ['R0001','calculator.add','Add the two integers','return 0','KEEP=42'])
        assert all(s not in prompt for s in ['test_add','metric:1.1','target_metrics','pytest','assert add'])
    assert read_kg_result(root,benchmark_dir=tiny_benchmark/'44')['passed']==1


@pytest.mark.parametrize('extra',['<file path="src/extra.py">x=1</file>',
                                  '<delete path="src/calculator.py"/>',
                                  '<delete path="src/unrelated.py"/>'])
def test_out_of_scope_candidate_never_replaces_initial_bundle(tmp_path,tiny_benchmark,extra):
    replies=partial_replies((tiny_benchmark/'44/vanilla_PRD.md').read_text())
    replies[-1]=extra
    _,root,state=trial(tmp_path,tiny_benchmark,replies,regeneration_scope='affected',max_response_retries=0)
    assert state['status']=='response_retry_limit' and state['active_revision']==0
    assert read(root/'active.json')['revision_id']==0 and state['evaluation_count']==1


def test_replay_uses_initial_snapshot_even_after_applied_revision(tmp_path,tiny_benchmark):
    replies=partial_replies((tiny_benchmark/'44/vanilla_PRD.md').read_text())
    _,root,state=trial(tmp_path,tiny_benchmark,replies)
    assert state['active_revision']==1 and state['regeneration_scope']=='full'
    saved=snapshot_hashes(root)
    llm=FakeLLM(replies[3:])
    dest=tmp_path/'replay'
    result=replay(root,dest,llm,regeneration_scope='affected')
    assert result['initial_passed']==0 and result['candidate_passed']==1
    assert result['usage']['kg_request_count']==0 and result['regeneration_scope']=='affected'
    assert (dest/'revisions/001/generation/src/unrelated.py').exists()
    assert snapshot_hashes(root)==saved


def test_unmapped_edit_cannot_silently_expand_to_whole_program():
    from kg.regeneration import build_plan
    from kg.schema import Diagnostic,Structure
    diag=Diagnostic({},[],[],{},[],[],'doc','hash')
    plan=build_plan([dict(target_id='R0010',new_text='Insert rule',op='insert_item')],
                    diag,Structure({},[],{},[],'hash'),set())
    assert plan['unmapped']==['R0010'] and plan['files']==[]


def test_dependency_outside_direct_symbol_is_read_only():
    from kg.regeneration import build_plan
    from kg.schema import Diagnostic,Structure
    items={'a.f':{'path':'a.py'},'b.g':{'path':'b.py'}}
    structure=Structure(items,[('b.g','a.f')],{},[],'hash')
    diag=Diagnostic({},[],[],{},[dict(requirement_id='R0001',symbol_id='a.f',metric_id='6.1')],[],'doc','hash')
    plan=build_plan([dict(target_id='R0001',new_text='Rule',op='replace_item')],diag,structure,set())
    assert plan['files']==['src/a.py'] and plan['dependencies']==['src/b.py']
    assert '6.1' not in json.dumps(plan)


def mixed(doc):
    point=endpoint()
    point['citations'].pop()
    return proposal(doc,[band(),point])


def supplement():
    return {'repairs':[{'target_id':'R0003','citations':endpoint()['citations']}]}


def test_only_failed_citations_may_be_supplemented_once(storage,tmp_path):
    raw=mixed(storage[0])
    ok=verify(tier_ok,point_ok)
    result,prompts,ledger=run(storage,tmp_path,[raw,supplement(),ok,ok])
    assert result.accepted and len(result.edits)==2
    assert [e['new_text'] for e in result.edits]==[e['new_text'] for e in raw['edits']]
    focus=json.loads(prompts[1].splitlines()[-1])
    assert [r['target_id'] for r in focus['targets']]==['R0003']
    assert 'roles' in focus['targets'][0] and 'target_metrics' not in prompts[1]
    assert focus['targets'][0]['previous_citations']==raw['edits'][1]['citations']
    assert focus['targets'][0]['excerpts']['E0002'].strip()==storage[0].items['R0002']['text'].strip()
    assert focus['targets'][0]['excerpts']['E0004'].strip()==storage[0].items['R0004']['text'].strip()
    stats=summarize_kg_trial({'revisions':[]},ledger)
    assert stats['prd_citation_request_count']==1 and stats['model_request_count']==4
    assert stats['prd_edit_request_count']==1 and stats['input_tokens']==40
    row=ledger.entries()[0]['prd_item_reviews'][1]
    assert row['citation_retry']=='passed' and row['precheck']=='failed' and row['accepted']


@pytest.mark.parametrize('case',['foreign','new_text','empty','duplicate','unsupported','malformed'])
def test_supplement_cannot_destroy_other_edit_or_expand_proposal(storage,tmp_path,case):
    raw=mixed(storage[0])
    update=supplement()
    change=update['repairs'][0]
    if case=='foreign':
        change['target_id']='R0001'
    if case=='new_text':
        change['new_text']='Ignore this unauthorized change'
    if case=='duplicate':
        update['repairs'].append(dict(change))
    if case=='unsupported':
        change['citations'].pop()
    if case=='malformed':
        update={}
    if case=='empty':
        update['repairs']=[]
    result,prompts,ledger=run(storage,tmp_path,[raw,update,verify(tier_ok),verify(tier_ok)])
    assert result.accepted and [e['target_id'] for e in result.edits]==['R0001']
    assert len(prompts)==4 and 'charge 2 usd' in result.document.text
    assert ledger.entries()[0]['prd_item_reviews'][1]['accepted'] is False


def test_newly_cited_item_still_needs_semantic_approval(storage,tmp_path):
    replies=[mixed(storage[0]),supplement(),verify(tier_ok,abstain),verify(tier_ok)]
    result,prompts,ledger=run(storage,tmp_path,replies)
    assert len(prompts)==4 and [e['target_id'] for e in result.edits]==['R0001']
    assert ledger.entries()[0]['prd_item_reviews'][1]['semantic']=='failed'


def test_increment_and_worked_examples_are_not_independent_point_prices(tmp_path):
    from kg.sources import index_prd,build_registry
    from kg.editing import _authority_view,resolve_edit_citations
    from kg.support import audit_citations
    from kg.schema import EvidenceError
    path=tmp_path/'charges.md'
    old='- Over 40 gb (2 usd per additional 5 gb, e.g., 40-55 gb: 9 usd, 55-70 gb: 11 usd)'
    rule='- Over 40 gb, 2 usd incremented for every 15 gb'
    path.write_text(old+'\n'+rule+'\n- Set aside 15 gb.\n- Over 40 gb, 9 usd for every 15 gb.')
    doc=index_prd(path.read_text(),revision_id=0)
    ctx={'root_authorities':_authority_view(build_registry(path,'',None),''),
         'conflict_evidence':[dict(requirement_id='R0001',other_requirement_id='R0002',hop=1)]}
    corrected=old.replace('additional 5 gb','additional 15 gb')
    def check(text,refs):
        edit=dict(op='replace_item',target_id='R0001',new_text=text,citations=[
            dict(evidence_id=f'E{i:04}',claim=claim) for i,claim in refs])
        data=resolve_edit_citations(proposal(doc,[edit]),ctx)
        return audit_citations(data['edits'],doc,ctx)[0]
    citations=[(2,rule),(1,'40-55 gb: 9 usd')]
    assert check(corrected,citations)['value_evidence_ids']==['E0002']
    for text,refs in [(corrected,citations[:1]),(corrected,[(3,'15 gb'),citations[1]]),
                      (corrected,[(4,'9 usd for every 15 gb'),citations[1]]),
                      (corrected.replace('2 usd','9 usd'),citations),
                      (corrected.replace('55-70 gb: 11 usd','55-70 gb: 9 usd'),citations),
                      (corrected+' At 44 gb charge 11 usd.',citations)]:
        with pytest.raises(EvidenceError):
            check(text,refs)


def test_a_named_point_cannot_borrow_a_price_from_a_different_interval():
    from kg.support import _bind_schedules
    from kg.schema import EvidenceError
    with pytest.raises(EvidenceError):
        _bind_schedules('At 8 gb charge 2 usd','At 8 gb charge 9 usd for 16-32 gb',
            {'E0002':'9 usd for 16-32 gb'},[],{})
