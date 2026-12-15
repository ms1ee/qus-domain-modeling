"""Ensure editor inputs preserve the same candidates and authority text."""
from copy import deepcopy
import json
from types import SimpleNamespace

import pytest

from context import ContextBudgetError
from kg import editing
from kg.requests import RequestLedger
from kg.schema import EvidenceError, digest
from test_kg_editing import edit_fixture
from test_kg_requests import JsonLLM


def sample(tmp_path):
    doc,registry,diag,proposal=edit_fixture(tmp_path)
    a,b=list(doc.items)[1:]
    diag.selected.append(b)
    diag.included_ties.append(b)
    diag.rows[b]=dict(diag.rows[a])
    diag.paths=[{'requirement_id':rid, 'symbol_id':'calc.add','metric_id':'6.1',
                 'path':['metric:6.1',test,'calc.add']}
                for rid in [a,b] for test in ['test:x','test:y']]
    diag.mapping_evidence=[{'requirement_id':a, 'symbol_id':'calc.add', 'concept':'sum',
        'pair_assessment':{'candidate_id':'M0001','requirement_id':a,'symbol_id':'calc.add',
                           'value_alignment':'different','reason':'sum'}}]
    diag.conflict_evidence=[{'requirement_id':a,'other_requirement_id':b,
        'prd_quote':doc.items[a]['text'],'other_quote':doc.items[b]['text'],
        'pair_assessment':{'reason':'Conflicting limits','comparisons':[{'scope_overlap':'yes'}]}}]
    c=editing.build_edit_context(document=doc,registry=registry,diagnostic=diag,
        validation={'passed':0,'total':1,'items':{}},history=[{'revision':0}],artifacts={})
    return doc,registry,diag,proposal,c


def test_prompt_uses_one_copy_and_preserves_paths_ties_and_citations(tmp_path):
    doc,registry,diag,_,context=sample(tmp_path)
    original=deepcopy(context)
    llm=JsonLLM(['{"status":"no_supported_edit"}'])
    editing.propose_prd_revision(llm,context=context,document=doc,registry=registry,
        diagnostic=diag,seen_prd_hashes={doc.sha256},ledger=RequestLedger(tmp_path),
        max_response_retries=0,output_dir=tmp_path/'attempt')
    assert original==context
    prompt,=llm.prompts
    assert prompt.count('Return the sum of two integers.')==1
    compact=json.loads(prompt[len(editing.EDIT_RULES):])
    assert list(compact['selected_items'])==diag.selected
    assert compact['included_ties']==diag.included_ties
    assert compact['ranking']==diag.rows
    assert compact['validation']==original['validation']
    assert ''.join(chunk if isinstance(chunk,str) else compact['selected_items'][chunk['item_id']]['text']
                   for chunk in compact['current_prd'])==doc.text
    assert compact['root_authorities'][0]['excerpts'][1]['quote_ref']=='current_prd'
    assert compact['root_authorities'][0]['excerpts'][1]['item_id']==diag.selected[0]
    assert compact['root_authorities'][1]==original['root_authorities'][1]
    assert len(compact['paths'])==2
    assert {(rid,tuple(p['path'])) for p in compact['paths'] for rid in p['requirement_ids']}=={
        (p['requirement_id'],tuple(p['path'])) for p in diag.paths}
    assert compact['mapping_evidence'][0]['pair_assessment']['value_alignment']=='different'
    assert compact['conflict_evidence'][0]['pair_assessment']['comparisons']==[{'scope_overlap':'yes'}]


def test_changed_prd_never_replaces_original_authority(tmp_path):
    doc,_,diag,_,context=sample(tmp_path)
    context['current_prd']=doc.text+'\nNew rule.'
    context['expected_prd_hash']=digest(context['current_prd'])
    assert editing.compact_edit_context(context)['root_authorities']==context['root_authorities']
    context['selected_items'][diag.selected[0]]['start']+=1
    with pytest.raises(EvidenceError):
        editing.compact_edit_context(context)


def test_limit_measurements_survive_refusal_and_do_not_drop_targets(tmp_path):
    doc,registry,diag,_,context=sample(tmp_path)
    llm=JsonLLM([])
    llm.runtime=SimpleNamespace(preflight=lambda prompt:{'tokens':len(prompt),'runtime':{'context_length':9300}})
    with pytest.raises(ContextBudgetError):
        editing.propose_prd_revision(llm,context=context,document=doc,registry=registry,diagnostic=diag,
            seen_prd_hashes={doc.sha256},ledger=RequestLedger(tmp_path),max_response_retries=0,
            output_dir=tmp_path/'attempt')
    measured=json.loads((tmp_path/'attempt/context-0.json').read_text())
    assert measured['fits'] is False and measured['input_budget']==84
    assert measured['selected_count']==2 and measured['path_groups']==2
    assert measured['original_tokens']>measured['rendered_tokens']>84
    assert not llm.prompts


def test_verification_and_retry_do_not_repeat_expanded_root_quotes(tmp_path):
    doc,registry,diag,proposal,context=sample(tmp_path)
    diag.conflict_evidence=[]
    context['conflict_evidence']=[]
    proposal['edits'][0]['citations']=[{'evidence_id':'E0002','claim':'Adding two integers.'}]
    bad=deepcopy(proposal)
    bad['edits'][0]['new_text']+='\n\n'
    llm=JsonLLM([json.dumps(bad),json.dumps(proposal),json.dumps({'checks':[{
        'supporting_ids':['E0002'],'checked_conflicts':[],'consistent':True,
        'index':0,'verdict':'supported','reason':'Explicit in the source.','change_kind':'clarification'}]})])
    decision=editing.propose_prd_revision(llm,context=context,document=doc,registry=registry,diagnostic=diag,
        seen_prd_hashes={doc.sha256},ledger=RequestLedger(tmp_path),max_response_retries=1,
        output_dir=tmp_path/'attempt')
    assert decision.accepted and decision.edits[0]['citations'][0]['quote']==doc.items[diag.selected[0]]['text']
    assert llm.prompts[1].count('Return the sum of two integers.')==1
    verify=json.loads(llm.prompts[2][len(editing.VERIFY_RULES):])
    assert verify['current_prd']==doc.text and verify['proposed_prd']==decision.document.text
    assert llm.prompts[2].count('Return the sum of two integers.')==1
    assert verify['edits'][0]['citations'][0]['claim']=='Adding two integers.'
