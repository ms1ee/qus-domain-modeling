import json
from copy import deepcopy
import pytest
from kg.editing import build_edit_context, validate_edit, propose_prd_revision, resolve_edit_citations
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


@pytest.mark.parametrize('op', ['replace_item', 'insert_item'])
def test_original_markdown_indentation_is_part_of_the_target_block(tmp_path, op):
    path=tmp_path/'selected.md'
    path.write_text('- Parent\n  - Return the sum.\n  - Keep this rule.')
    registry=build_registry(path,'add(a, b) returns the sum.',None)
    doc=index_prd(path.read_text(),revision_id=0)
    rid=list(doc.items)[1]
    diagnostic=Diagnostic({rid:{'score':1.0}},[rid],[],{},[],[],doc.sha256,'code')
    line='  - Return the sum of a and b.'
    edit={'op':op,'target_id':rid,'new_text':line,'citations':doc.items[rid]['citations']}
    proposal={'status':'edit','expected_prd_hash':doc.sha256,'edits':[edit]}
    def validate():
        return validate_edit(proposal,document=doc,registry=registry,diagnostic=diagnostic,
                             seen_prd_hashes={doc.sha256})
    result=validate()
    assert result.accepted and result.edits[0]['new_text']==line
    assert result.document.text.endswith(line+'\n  - Keep this rule.')
    for invalid in (line.lstrip(), ' '+line, '\t'+line.lstrip(), line+' ', line+'\n', '\n'+line):
        edit['new_text']=invalid
        with pytest.raises(EvidenceError,match='whitespace|indentation'):
            validate()


def test_editor_id_example_is_an_actual_identifier_not_an_instruction():
    from kg.editing import EDIT_RULES
    assert '"evidence_id":"E0001"' in EDIT_RULES
    assert 'preserve the target' in EDIT_RULES.lower() and 'indentation' in EDIT_RULES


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


def test_editor_can_select_runner_owned_root_evidence_without_copying_offsets(tmp_path):
    d,r,g,p=edit_fixture(tmp_path)
    context=build_edit_context(document=d,registry=r,diagnostic=g,
        validation={'passed':0,'total':1,'items':{}},history=[],artifacts={})
    eid=context['root_authorities'][1]['excerpts'][0]['evidence_id']
    p['edits'][0]['citations']=[{'evidence_id':eid,'claim':'The interface defines returning the sum.'}]
    llm=JsonLLM([json.dumps(p),json.dumps({'checks':[{'index':0,'verdict':'supported',
        'supporting_ids':[eid],'checked_conflicts':[],'consistent':True,
        'change_kind':'clarification','reason':'Makes the existing operation explicit.'}]})])
    result=propose_prd_revision(llm,context=context,document=d,registry=r,diagnostic=g,
        seen_prd_hashes={d.sha256},ledger=RequestLedger(tmp_path),max_response_retries=0,
        output_dir=tmp_path/'attempt')
    assert result.accepted
    citation=result.edits[0]['citations'][0]
    assert citation['source_id']=='interface'
    assert citation['start']==0 and citation['end']==26
    assert citation['quote']=='add(a, b) returns the sum.'
    assert citation['sha256']==r.sources['interface']['sha256']


def test_repeated_invalid_proposal_gets_specific_distinct_correction_context(tmp_path):
    d,r,g,p=edit_fixture(tmp_path)
    bad=deepcopy(p);bad['edits'][0]['new_text']+='\n\n'
    llm=JsonLLM([json.dumps(bad)]*3)
    result=propose_prd_revision(llm,context={'current_prd':d.text},document=d,registry=r,diagnostic=g,
        seen_prd_hashes={d.sha256},ledger=RequestLedger(tmp_path),max_response_retries=2,
        output_dir=tmp_path/'attempt')
    assert not result.accepted
    assert len(llm.prompts)==3 and llm.prompts[1]!=llm.prompts[2]
    assert json.dumps(bad,ensure_ascii=False) in llm.prompts[1]
    assert 'outer whitespace' in llm.prompts[1]
    assert d.text.endswith('Keep this unrelated rule.')


@pytest.mark.parametrize('citation', [
    {'evidence_id':'E9999','claim':'Foreign evidence'},
    {'evidence_id':'E0002','claim':'Forged evidence','quote':'Return 999.'},
])
def test_evidence_selection_cannot_invent_or_override_root_excerpt(tmp_path,citation):
    d,r,g,p=edit_fixture(tmp_path)
    context=build_edit_context(document=d,registry=r,diagnostic=g,
        validation={'passed':0,'total':1,'items':{}},history=[],artifacts={})
    p['edits'][0]['citations']=[citation]
    with pytest.raises(EvidenceError):
        resolve_edit_citations(p,context)


def test_edit_feedback_rejects_stale_diagnostic(tmp_path):
    d,r,g,_=edit_fixture(tmp_path)
    g.prd_hash='another revision'
    with pytest.raises(EvidenceError,match='different revisions'):
        build_edit_context(document=d,registry=r,diagnostic=g,validation={},history=[],artifacts={})
