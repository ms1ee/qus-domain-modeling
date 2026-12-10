import json
from pathlib import Path
import pytest

from kg.extract import extract_structure
from kg.sources import index_prd
from kg.editing import validate_edit, propose_prd_revision, canonical_prd
from kg.requests import RequestLedger
from kg.results import read_kg_result, file_hash
from kg.schema import EvidenceError, ResponseLimitError, digest
from test_kg_controller import trial, responses
from test_kg_editing import edit_fixture
from test_kg_requests import JsonLLM
from test_repair import GOOD, BAD


def static_case(tmp_path, body, commands=None):
    src=tmp_path/'src';src.mkdir()
    tests=tmp_path/'evaluation';tests.mkdir()
    (src/'m.py').write_text('class A:\n    def f(self): pass\nclass B:\n    def f(self): pass\n')
    (tests/'test_x.py').write_text(body)
    return extract_structure(src,tests,{'1':commands or ['pytest evaluation/test_x.py::test_one']})


def test_receiver_binding_order_is_preserved(tmp_path):
    s=static_case(tmp_path,'from m import A,B\ndef test_one():\n    x=A()\n    x.f()\n    x=B()\n')
    assert 'm.A.f' in s.metrics['1']['targets']
    assert 'm.B.f' not in s.metrics['1']['targets']


def test_unrelated_local_import_and_uncalled_nested_function_do_not_leak(tmp_path):
    s=static_case(tmp_path,'from m import A as X\ndef test_one():\n    x=X()\n    x.f()\n'
        '    def unused():\n        from m import B\n        B().f()\n'
        'def test_two():\n    from m import B as X\n    x=X()\n    x.f()\n')
    assert s.metrics['1']['targets']==['m.A','m.A.f']
    assert s.metrics['1']['resolved']


def test_one_unmapped_command_makes_scored_item_unknown(tmp_path):
    s=static_case(tmp_path,'from m import A\ndef test_one():\n    A()\n'
        'def test_two(mystery):\n    mystery.f()\n',
        ['pytest evaluation/test_x.py::test_one','pytest evaluation/test_x.py::test_two'])
    assert not s.metrics['1']['resolved']


def test_branch_receiver_is_unknown_instead_of_false_specific_target(tmp_path):
    s=static_case(tmp_path,'from m import A,B\ndef test_one(flag):\n    x=A()\n'
        '    if flag:\n        x=B()\n    x.f()\n')
    assert not s.metrics['1']['resolved']


@pytest.mark.parametrize('op',['replace_item','insert_item'])
def test_duplicate_block_text_keeps_ids_and_citations_by_position(op):
    old=index_prd('Alpha.\n\nBeta.',revision_id=0)
    a,b=list(old.items.values())
    edit={'op':op,'target_id':b['id'],'new_text':'Alpha.','citations':b['citations']}
    text='Alpha.\n\nAlpha.' if op=='replace_item' else 'Alpha.\n\nBeta.\n\nAlpha.'
    new=index_prd(text,revision_id=1,previous=old,edits=[edit])
    first=list(new.items.values())[0]
    assert first['id']==a['id'] and first['citations']==a['citations']
    if op=='replace_item':
        assert list(new.items.values())[1]['id']==b['id']
    else:
        assert list(new.items.values())[-1]['id'] not in old.items


def test_verifier_sees_independent_authority_context(tmp_path):
    d,r,g,p=edit_fixture(tmp_path)
    source=r.sources['interface']
    source['text']='The retry limit is 5. The fare is unspecified.'
    from kg.schema import digest
    source['sha256']=digest(source['text'])
    start=source['text'].index('5')
    p['edits'][0]['new_text']='The fare is 5.'
    p['edits'][0]['citations']=[{'source_id':'interface','sha256':source['sha256'],
        'start':start,'end':start+1,'quote':'5','claim':'The fare is 5.'}]
    llm=JsonLLM([json.dumps(p),json.dumps({'checks':[{'index':0,'verdict':'unsupported',
        'reason':'The number is a retry limit.','change_kind':'correction'}]})])
    decision=propose_prd_revision(llm,context={},document=d,registry=r,diagnostic=g,
        seen_prd_hashes={d.sha256},ledger=RequestLedger(tmp_path),max_response_retries=0,output_dir=tmp_path/'edit')
    assert not decision.accepted
    assert 'The retry limit is 5. The fare is unspecified.' in llm.prompts[1]


def test_layout_only_prose_edits_do_not_create_another_sample(tmp_path):
    d,r,g,p=edit_fixture(tmp_path)
    rid=p['edits'][0]['target_id']
    p['edits'][0]['new_text']=d.items[rid]['text'].replace('the sum','the  sum')
    with pytest.raises(EvidenceError,match='layout|equivalent'):
        validate_edit(p,document=d,registry=r,diagnostic=g,seen_prd_hashes={d.sha256})


def test_malformed_edit_envelopes_are_format_exhaustion(tmp_path):
    d,r,g,p=edit_fixture(tmp_path)
    ledger=RequestLedger(tmp_path)
    result=propose_prd_revision(JsonLLM(['[]','{}','"hello"','null']),context={},document=d,registry=r,
        diagnostic=g,seen_prd_hashes={d.sha256},ledger=ledger,max_response_retries=3,output_dir=tmp_path/'edit')
    assert result.status=='response_retry_limit'
    assert all(x['status']=='format_error' for x in ledger.entries())


@pytest.mark.parametrize('mutation',['frozen_prd','pointer_prd','false_passed'])
def test_bundle_binds_actual_generation_inputs_and_parent_state(tmp_path,tiny_benchmark,mutation):
    _,run,state=trial(tmp_path,tiny_benchmark,[GOOD])
    if mutation=='frozen_prd':
        path=run/'revisions/000/generation/inputs.json'
        value=json.loads(path.read_text());value['prd']='Unrelated PRD.'
        path.write_text(json.dumps(value))
    elif mutation=='pointer_prd':
        path=run/'revisions/000/PRD.md';path.write_text('Unrelated PRD.')
        active=json.loads((run/'active.json').read_text());active['prd_hash']=file_hash(path)
        (run/'active.json').write_text(json.dumps(active))
    else:
        state.update(active_revision=None,final_passed=None)
        (run/'active.json').unlink()
        (run/'run.json').write_text(json.dumps(state))
    assert read_kg_result(run,benchmark_dir=tiny_benchmark/'44')['status']=='integrity_error'


def test_reader_replays_started_request_after_outer_checkpoint(tmp_path,tiny_benchmark):
    _,run,state=trial(tmp_path,tiny_benchmark,[GOOD])
    state['status']='running';(run/'run.json').write_text(json.dumps(state))
    RequestLedger(run).event('pending',purpose='kg_link',status='started',usage=None,retry=0)
    row=read_kg_result(run,benchmark_dir=tiny_benchmark/'44')
    assert row['model_request_count']==2
    assert row['input_tokens'] is None and row['input_tokens_known']==100


def test_root_result_contains_outer_counts_and_policy(tmp_path,tiny_benchmark):
    prd=(tiny_benchmark/'44/vanilla_PRD.md').read_text()
    _,run,state=trial(tmp_path,tiny_benchmark,responses(prd))
    result=json.loads((run/'result.json').read_text())
    for name in ('initial_passed','model_request_count','repair_policy','prd_repairs_used'):
        assert result.get(name)==state[name]


def test_unmeasured_latest_candidate_has_null_candidate_score(tmp_path,tiny_benchmark):
    prd=(tiny_benchmark/'44/vanilla_PRD.md').read_text()
    _,run,state=trial(tmp_path,tiny_benchmark,responses(prd,second=''),max_response_retries=0)
    assert state['latest_candidate_passed'] is None and state['final_passed']==0


def test_duplicate_preexisting_and_multiple_replacements_keep_lineage():
    old=index_prd('Alpha.\n\nAlpha.\n\nBeta.\n\nGamma.',revision_id=0)
    a,b,c,d=list(old.items.values())
    edits=[{'op':'replace_item','target_id':item['id'],'new_text':'Same.',
            'citations':item['citations']} for item in (c,d)]
    new=index_prd('Alpha.\n\nAlpha.\n\nSame.\n\nSame.',revision_id=1,previous=old,edits=edits)
    assert list(new.items)==list(old.items)
    assert all(new.items[key]['citations']==value['citations'] for key,value in old.items.items())


@pytest.mark.parametrize('text',['Use `a  b`.','Return "a  b".',"Return 'a  b'.",
                                '```python\nx = "a  b"\n```','    preserve  indentation'])
def test_layout_normalization_preserves_meaning_bearing_whitespace(text):
    assert canonical_prd(text)!=canonical_prd(text.replace('  ',' '))


def test_layout_variant_of_a_previous_revision_is_rejected(tmp_path):
    d,r,g,p=edit_fixture(tmp_path)
    candidate=validate_edit(p,document=d,registry=r,diagnostic=g,seen_prd_hashes={d.sha256})
    p['edits'][0]['new_text']=p['edits'][0]['new_text'].replace('the two','the  two')
    with pytest.raises(EvidenceError,match='equivalent|repeated'):
        validate_edit(p,document=d,registry=r,diagnostic=g,seen_prd_hashes={d.sha256},
                      seen_canonical_hashes={digest(canonical_prd(candidate.document.text))})


@pytest.mark.parametrize('reason',[None,'','   '])
def test_support_verdict_requires_an_explanation(tmp_path,reason):
    d,r,g,p=edit_fixture(tmp_path)
    llm=JsonLLM([json.dumps(p),json.dumps({'checks':[{'index':0,'verdict':'supported',
        'reason':reason,'change_kind':'clarification'}]})])
    with pytest.raises(ResponseLimitError) as error:
        propose_prd_revision(llm,context={},document=d,registry=r,diagnostic=g,
            seen_prd_hashes={d.sha256},ledger=RequestLedger(tmp_path),max_response_retries=0,output_dir=tmp_path/'edit')
    assert error.value.stage=='prd_verify'


def test_verifier_format_only_verdict_does_not_trigger_generation(tmp_path):
    d,r,g,p=edit_fixture(tmp_path)
    ledger=RequestLedger(tmp_path)
    llm=JsonLLM([json.dumps(p),json.dumps({'checks':[{'index':0,'verdict':'supported',
        'reason':'No meaningful clarification.','change_kind':'no_change'}]})])
    result=propose_prd_revision(llm,context={},document=d,registry=r,diagnostic=g,
        seen_prd_hashes={d.sha256},ledger=ledger,max_response_retries=0,output_dir=tmp_path/'edit')
    assert not result.accepted and ledger.entries()[0]['status']=='evidence_rejected'


def test_no_active_reader_replays_ledger_without_writing(tmp_path,tiny_benchmark):
    _,run,state=trial(tmp_path,tiny_benchmark,[''],max_response_retries=0)
    RequestLedger(run).event('pending',purpose='kg_link',status='started',usage=None,retry=0)
    before={str(p.relative_to(run)):p.read_bytes() for p in run.rglob('*') if p.is_file()}
    row=read_kg_result(run,benchmark_dir=tiny_benchmark/'44')
    after={str(p.relative_to(run)):p.read_bytes() for p in run.rglob('*') if p.is_file()}
    assert row['model_request_count']==2 and row['token_usage_missing_requests']==1
    assert row['final_passed'] is None and before==after


def test_torn_final_ledger_event_keeps_started_usage_unknown(tmp_path):
    ledger=RequestLedger(tmp_path)
    ledger.event('0',purpose='prd_edit',status='started',usage=None)
    with ledger.path.open('a') as stream:
        stream.write('{"request_id":"0","status":"complete","usage":')
    assert ledger.entries()==[{'request_id':'0','purpose':'prd_edit','status':'started','usage':None}]


def test_root_result_metrics_remain_outer_after_rollback(tmp_path,tiny_benchmark):
    from test_kg_controller import two_items
    two_items(tiny_benchmark)
    prd=(tiny_benchmark/'44/vanilla_PRD.md').read_text()
    _,run,state=trial(tmp_path,tiny_benchmark,responses(prd,GOOD,BAD))
    result=json.loads((run/'result.json').read_text())
    assert result['active_revision']==0 and result['latest_candidate_passed']==0
    assert result['model_request_count']==5 and result['initial_passed']==1
    assert result['rollback_count']==1 and result['prd_repairs_used']==1
