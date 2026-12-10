import json
from copy import deepcopy
import pytest
from kg.editing import build_edit_context, validate_edit, propose_prd_revision
from kg.requests import RequestLedger
from kg.schema import Diagnostic, EvidenceError
from kg.sources import build_registry, index_prd
from test_kg_requests import JsonLLM


def edit_fixture(tmp_path):
    p=tmp_path/'selected.md';p.write_text('# Rule\n\nReturn the sum of two integers.\n\nKeep this unrelated rule.')
    registry=build_registry(p,'add(a, b) returns the sum.',None)
    doc=index_prd(p.read_text(),revision_id=0)
    rid=list(doc.items)[1]
    diag=Diagnostic({rid:{'score':1.0}},[rid],[],{},[],[],doc.sha256,'code')
    citation=doc.items[rid]['citations'][0]
    proposal={'status':'edit','expected_prd_hash':doc.sha256,'edits':[
        {'op':'replace_item','target_id':rid,'new_text':'Add the two integers and return their sum.',
         'citations':[citation]}]}
    return doc,registry,diag,proposal


def test_editor_receives_level_two_and_graph_only(tmp_path):
    d,r,g,p=edit_fixture(tmp_path)
    context=build_edit_context(document=d,registry=r,diagnostic=g,
        validation={'passed':0,'total':1,'items':{'1':{'status':'error','cases':[
          {'node':'HIDDEN_TEST','message':'EXPECTED_VALUE','command':'pytest SECRET'}]}}},
        history=[{'revision':0,'passed':0,'raw_response':'OTHER_TRIAL_SECRET'}],artifacts={})
    s=json.dumps(context)
    assert all(word not in s for word in ('HIDDEN_TEST','EXPECTED_VALUE','SECRET','OTHER_TRIAL'))
    assert context['validation']['items']['1']['status'] == 'fail'


def test_generated_constant_and_self_citation_cannot_support_edit(tmp_path):
    d,r,g,p=edit_fixture(tmp_path)
    for source_id in ('code:fare.py','prd:revision-1'):
        bad=deepcopy(p);bad['edits'][0]['citations'][0]['source_id']=source_id
        with pytest.raises(EvidenceError):
            validate_edit(bad,document=d,registry=r,diagnostic=g,seen_prd_hashes={d.sha256})


def test_grounded_insertion_preserves_unrelated_text(tmp_path):
    d,r,g,p=edit_fixture(tmp_path)
    p['edits'][0]['op']='insert_item'
    decision=validate_edit(p,document=d,registry=r,diagnostic=g,seen_prd_hashes={d.sha256})
    assert decision.accepted
    assert 'Keep this unrelated rule.' in decision.document.text
    assert 'Return the sum of two integers.' in decision.document.text
    assert len(decision.document.items)==len(d.items)+1


def test_wrong_target_and_overlapping_edits_rejected(tmp_path):
    d,r,g,p=edit_fixture(tmp_path)
    for edits in ([{**p['edits'][0],'target_id':list(d.items)[2]}],p['edits']*2):
        with pytest.raises(EvidenceError):
            validate_edit({**p,'edits':edits},document=d,registry=r,diagnostic=g,seen_prd_hashes={d.sha256})


def test_repeated_prd_never_regenerates(tmp_path):
    d,r,g,p=edit_fixture(tmp_path)
    candidate=validate_edit(p,document=d,registry=r,diagnostic=g,seen_prd_hashes={d.sha256})
    with pytest.raises(EvidenceError,match='repeated'):
        validate_edit(p,document=d,registry=r,diagnostic=g,seen_prd_hashes={d.sha256,candidate.document.sha256})


@pytest.mark.parametrize('verdict',['unsupported','uncertain'])
def test_real_quote_with_wrong_meaning_rejected(tmp_path,verdict):
    d,r,g,p=edit_fixture(tmp_path)
    llm=JsonLLM([json.dumps(p),json.dumps({'checks':[{'index':0,'verdict':verdict,'reason':'Not established.',
                                                  'change_kind':'clarification'}]})])
    result=propose_prd_revision(llm,context={'current_prd':d.text},document=d,registry=r,diagnostic=g,
              seen_prd_hashes={d.sha256},ledger=RequestLedger(tmp_path),max_response_retries=0,
              output_dir=tmp_path/'attempt')
    assert not result.accepted
    assert result.status=='no_supported_prd_repair'


def test_unresolved_conflict_cannot_be_decided_from_scores(tmp_path):
    d,r,g,p=edit_fixture(tmp_path)
    llm=JsonLLM([json.dumps(p),json.dumps({'checks':[{'index':0,'verdict':'uncertain','reason':'Conflict unresolved.',
                                                  'change_kind':'correction'}]})])
    result=propose_prd_revision(llm,context={'validation':{'passed':0,'total':1}},document=d,registry=r,
        diagnostic=g,seen_prd_hashes={d.sha256},ledger=RequestLedger(tmp_path),max_response_retries=0,
        output_dir=tmp_path/'attempt')
    assert not result.accepted
    assert 'validation' not in llm.prompts[1]
