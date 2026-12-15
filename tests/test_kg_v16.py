"""Boundary evidence, provenance-safe relation review, and offline proposal metrics."""
import json
from copy import deepcopy
from types import SimpleNamespace

import networkx as nx
import pytest

from kg.editing import _authority_view
from kg.evidence import evidence_candidates
from kg.requests import RequestLedger
from kg.schema import EvidenceError
from kg.sources import build_registry, index_prd
from kg.support import audit_citations
from test_kg_requests import JsonLLM


@pytest.fixture
def fees(tmp_path):
    path = tmp_path/'fee.md'
    path.write_text('# Fee\n- 10-20 km (4 yuan), 20-30 km (8 yuan).\n'
                    '- Boundary values belong to the next higher tier:\n'
                    '  - At 20 km charge 4 yuan.\n- 8 yuan for 20-30 km.\n'
                    '- Wait 8 minutes.\n- 0-8 km (3 yuan).\n- 8 yuan for 50-60 km.\n## 8. Setup')
    doc = index_prd(path.read_text(),revision_id=0)
    ctx = {'selected_items':{r:doc.items[r] for r in ('R0004','R0002','R0005')},
           'current_prd':doc.text, 'reference_items':{},
           'conflict_evidence':[{'requirement_id':'R0004','other_requirement_id':r,'hop':1}
                                for r in ['R0002','R0005']],
           'root_authorities':_authority_view(build_registry(path,'',None),'')}
    ctx['root_authorities'][0]['excerpts'][2]['evidence_id']='E0200'
    return doc,ctx


def propose(doc, *rows):
    return [{'op':'replace_item','target_id':'R0004','new_text':doc.items['R0004']['text'].replace('4 yuan','8 yuan'),
             'citations':[doc.items[f'R{i:04}']['citations'][0] for i in rows]}]


def test_value_and_independent_boundary_condition_are_reviewable(fees):
    doc,ctx=fees
    with pytest.raises(EvidenceError,match='corroboration'):
        audit_citations(propose(doc,4,2),doc,ctx)
    result=audit_citations(propose(doc,4,2,3,5),doc,ctx)[0]
    assert result['condition_evidence_ids']==['E0200']
    assert result['value_evidence_ids']==['E0002','E0005']
    hints=evidence_candidates(ctx)['R0004']
    assert hints['governing_context']==['E0200']
    assert hints['rule_excerpts']=={eid:doc.items[rid]['text'] for eid,rid in
                                   [('E0200','R0003'),('E0002','R0002'),('E0005','R0005')]}
    assert 'E0006' not in json.dumps(hints)


@pytest.mark.parametrize('extra',[6,7,8,9])
def test_same_number_is_not_independent_corroboration(fees,extra):
    doc,ctx=fees
    with pytest.raises(EvidenceError):
        audit_citations(propose(doc,4,2,extra),doc,ctx)


def test_changed_quantity_requires_its_own_unit_and_applicable_range(fees):
    doc,ctx=fees
    ctx['conflict_evidence']=[]
    for row in [6,7,8,9]:
        with pytest.raises(EvidenceError):
            audit_citations(propose(doc,4,row,3),doc,ctx)
    edit=propose(doc,4,2,3,6)
    edit[0]['citations'][-1]={**edit[0]['citations'][-1],'claim':'8 yuan'}
    with pytest.raises(EvidenceError):
        audit_citations(edit,doc,ctx)


def test_review_links_are_anchored_but_never_promote_targets(fees,tmp_path):
    from kg.relations import relation_candidates, review_relations, with_relations, attach_relations
    from kg.results import summarize_kg_trial
    doc,ctx=fees
    diag=SimpleNamespace(selected=['R0004'],conflict_partners=['R0002','R0005'],
                         conflict_evidence=ctx['conflict_evidence'])
    pairs=relation_candidates(doc,diag)
    assert any(set(p['ids'])=={'R0003','R0004'} for p in pairs)
    assert all(not set(p['ids']).intersection({'R0006','R0007','R0008','R0009'}) for p in pairs)
    def answer(p):
        links=[]
        if set(p['ids'])=={'R0003','R0004'}:
            links=[dict(relation='applies_to',source='R0003',target='R0004',
                        source_quote='Boundary values',target_quote='20 km',scope='boundary assignment')]
        return json.dumps(dict(candidate_id=p['candidate_id'],status='linked' if links else 'none',links=links))
    llm=JsonLLM([answer(p) for p in pairs])
    ledger=RequestLedger(tmp_path)
    links,stats=review_relations(llm,document=doc,diagnostic=diag,ledger=ledger,
                                 max_response_retries=0,output_dir=tmp_path/'relations')
    assert len(links)==stats['linked']==1
    assert stats['unresolved']==0
    assert all('E0200' not in p and 'failed' not in p and 'R0009' not in p for p in llm.prompts)
    totals=summarize_kg_trial({'revisions':[{'relations':stats}]},ledger)
    assert totals['kg_request_count']==totals['kg_relation_request_count']==len(pairs)
    assert totals['relation_candidate_count']==len(pairs)
    g=nx.MultiDiGraph()
    g.add_nodes_from(doc.items)
    attach_relations(g,doc,links)
    edge=g['R0003']['R0004'][0]
    assert edge['relation']=='applies_to' and edge['method']=='llm_inferred'
    modified=deepcopy(links)
    modified[0]['source_quote']='fabricated'
    with pytest.raises(EvidenceError):
        attach_relations(g,doc,modified)
    new=with_relations(ctx,links)
    assert new['selected_items']==ctx['selected_items'] and 'R0003' not in new['selected_items']
    assert 'relation_evidence' not in ctx and new['relation_evidence'][0]['scope']=='boundary assignment'
    assert 'E0200' in json.dumps(evidence_candidates(new)['R0004'])
    with pytest.raises(EvidenceError):
        audit_citations(propose(doc,4,2),doc,new)


def test_invalid_relation_is_recorded_and_abstains(fees,tmp_path):
    from kg.relations import relation_candidates, review_relations
    doc,ctx=fees
    diag=SimpleNamespace(selected=['R0004'],conflict_partners=[],conflict_evidence=[])
    pairs=relation_candidates(doc,diag)
    assert pairs
    llm=JsonLLM([json.dumps({'candidate_id':p['candidate_id'],'status':'linked','links':[
        dict(relation='supports',source='R0003',target='R0009',source_quote='fake',
             target_quote='fake',scope='test')]}) for p in pairs])
    links,stats=review_relations(llm,document=doc,diagnostic=diag,ledger=RequestLedger(tmp_path),
                                 max_response_retries=0,output_dir=tmp_path/'bad')
    assert not links and stats['unresolved']==len(pairs)


def test_disputed_cases_cannot_endorse_prices_or_reverse_the_parent(fees):
    from kg.relations import relation_candidates, _validate
    doc,ctx=fees
    diag=SimpleNamespace(selected=['R0004'],conflict_partners=['R0002','R0005'],
                         conflict_evidence=ctx['conflict_evidence'])
    pairs={tuple(p['ids']):p for p in relation_candidates(doc,diag)}
    for key in [('R0002','R0004'),('R0003','R0004')]:
        pair=pairs[key]
        assert 'supports' not in pair['allowed']
        a,b=key
        for role in ('supports','example_of'):
            link=dict(source=a,target=b,relation=role,source_quote=doc.items[a]['text'],
                      target_quote=doc.items[b]['text'],scope='tier')
            with pytest.raises(EvidenceError):
                _validate(dict(status='linked',candidate_id=pair['candidate_id'],links=[link]),pair,doc)
    assert 'supports' in pairs['R0002','R0005']['allowed']


def test_excluded_alternative_is_not_a_corroboration_candidate():
    from kg.relations import relation_candidates
    items=index_prd('- Use a scan instead of a priority queue.\n- Use a priority queue.\n'
                    '- Implement a priority queue class.',revision_id=0)
    diag=SimpleNamespace(selected=['R0001'],conflict_partners=['R0002'],
                         conflict_evidence=[{'requirement_id':'R0001','other_requirement_id':'R0002'}])
    pairs=relation_candidates(items,diag)
    assert all('R0001' not in p['ids'] for p in pairs)
    assert any(p['ids']==['R0002','R0003'] for p in pairs)


def test_partial_schedules_restrict_scope_and_endpoints_keep_both_sides(fees):
    from kg.relations import relation_candidates, _validate
    doc,ctx=fees
    doc=index_prd(doc.text.replace('8 yuan for 20-30 km.', '8 yuan for 20-30 km, 10 yuan for 30-40 km.'),
                  revision_id=0)
    diag=SimpleNamespace(selected=['R0004'],conflict_partners=['R0002','R0005'],
                         conflict_evidence=ctx['conflict_evidence'])
    pairs={tuple(p['ids']):p for p in relation_candidates(doc,diag)}
    pair=pairs['R0002','R0005']
    assert pair['allowed']==['supports']
    link=dict(source='R0002',target='R0005',relation='supports',scope='20-30 km',
              source_quote=doc.items['R0002']['text'],target_quote=doc.items['R0005']['text'])
    def verdict():
        return _validate(dict(status='linked',candidate_id=pair['candidate_id'],links=[link]),pair,doc)
    with pytest.raises(EvidenceError):
        verdict()
    link.update(source_quote='20-30 km (8 yuan)',target_quote='8 yuan for 20-30 km')
    assert verdict()['links']
    pair=pairs['R0002','R0004']
    assert 'Boundary values' in pair['list_context']
    link.update(relation='applies_to',target='R0004',target_quote='20 km')
    with pytest.raises(EvidenceError):
        verdict()
    link['source_quote']=doc.items['R0002']['text']
    assert verdict()['links']


def test_case_entering_a_band_does_not_expand_to_another_boundary():
    from kg.relations import _bands, _boundary_bands
    schedule=_bands('10-20 km, 20-30 km, 30-50 km')
    assert _boundary_bands(schedule,'20 km entering 20-30 km')==[('km','10','20'),('km','20','30')]


def test_original_case_is_context_only_when_explicitly_reproduced_with_independent_proof(fees):
    from kg.support import support_issues
    doc,ctx=fees
    edit=propose(doc,4,2,3,5)
    original=edit[0]['citations'][0]
    edit[0]['citations'][0]={**original,'claim':'At 20 km charge 4 yuan.'}
    audit=audit_citations(edit,doc,ctx)[0]
    assert audit['before_only_ids']==['E0004']
    proof=['E0002','E0200','E0005']
    check={'verdict':'supported','change_kind':'correction','consistent':True,
           'reason':'Both sources price the interval consistently with the boundary rule.',
           'checked_conflicts':['R0002','R0005'],'supporting_ids':proof}
    assert support_issues(check,audit)==[]
    for ids in [proof[:-1],proof[1:],proof[::2],proof+['E9999'],proof*2,[]]:
        assert 'supporting_ids' in support_issues({**check,'supporting_ids':ids},audit)
    assert 'checked_conflicts' in support_issues({**check,'checked_conflicts':['R0002']},audit)
    assert 'verdict' in support_issues({**check,'verdict':'uncertain'},audit)
    edit[0]['citations'][0]['claim']='The correct interval starts here.'
    assert audit_citations(edit,doc,ctx)[0]['before_only_ids']==[]
    edit[0]['citations'][0]=original
    edit[0]['new_text']+=' Change another rule.'
    assert audit_citations(edit,doc,ctx)[0]['before_only_ids']==[]


def test_scope_length_does_not_invalidate_a_grounded_link(fees):
    from kg.relations import relation_candidates, _validate
    doc,ctx=fees
    diag=SimpleNamespace(selected=['R0004'],conflict_partners=[],conflict_evidence=[])
    pair=relation_candidates(doc,diag)[0]
    link=dict(source='R0003',target='R0004',relation='applies_to',source_quote='Boundary values',
              target_quote='20 km',scope='Applicable boundary condition. '*8)
    response=dict(status='linked',candidate_id=pair['candidate_id'],links=[link])
    assert _validate(response,pair,doc)['links'][0]['scope']==link['scope']
    link['scope']=' '
    with pytest.raises(EvidenceError):
        _validate(response,pair,doc)


def test_oversize_relation_notes_keep_relation_ids_and_required_context(tmp_path):
    from kg.editing import prepare_edit_request, EDIT_RULES
    from test_kg_compact import sample
    _,_,_,_,ctx=sample(tmp_path)
    note='Review detail. '*1000
    edge={'source':'R0001','target':'R0002','relation':'supports','scope':note}
    ctx['relation_evidence']=[edge]
    def preflight(prompt):
        return {'tokens':30000 if note in prompt else 1000,'runtime':{'context_length':32768}}
    llm=SimpleNamespace(runtime=SimpleNamespace(preflight=preflight))
    data=json.loads(prepare_edit_request(llm,ctx,'',tmp_path/'size.json')[len(EDIT_RULES):])
    assert data['relation_evidence']==[{k:v for k,v in edge.items() if k!='scope'}]
    assert ctx['relation_evidence'][0]['scope']==note
    assert data['conflict_evidence'] and data['root_authorities'] and data['evidence_candidates']


def test_claim_retry_explicitly_separates_the_old_assertion_from_new_source(fees):
    from kg.editing import _correction
    doc,ctx=fees
    feedback=_correction(0,{'edits':propose(doc,4,2)},'E0004 does not state the claimed numeric value',
                         [],'citation',hints=evidence_candidates(ctx))
    assert 'governing_context' in feedback and 'new_text' in feedback and 'rule_excerpts' in feedback
    assert 'Boundary values' in feedback and 'Wait 8 minutes' not in feedback


def test_posthoc_separates_exact_rejections_nonexact_and_unmapped(fees):
    from kg.analysis import proposal_metrics
    doc,_=fees
    exact=propose(doc,4,2,3)[0]
    other={**exact,'new_text':'Different wording.'}
    unrelated={**exact,'target_id':'R0002'}
    log={'edits':[{'original':exact['new_text'].strip(),'modified':doc.items['R0004']['text'].strip()}]}
    stats=proposal_metrics(doc.items,log,[('one',False,[exact]),('two',True,[other,unrelated])])
    assert stats['exact_rejected']==1 and stats['nonexact_accepted']==1
    assert stats['unmapped']==1 and stats['evaluable']==2 and stats['exact_rate']==0.5
    assert proposal_metrics(doc.items,None,[('one',True,[exact])])['exact_rate'] is None
    log['edits']*=2
    assert proposal_metrics(doc.items,log,[('one',False,[exact])])['evaluable']==0


def test_offline_review_uses_saved_answers_and_marks_duplicate_and_missing(fees,tmp_path):
    from kg.analysis import analyze_proposals
    doc,_=fees
    row=propose(doc,4,2,3)[0]
    log={'edits':[{'original':row['new_text'].strip(),'modified':doc.items['R0004']['text'].strip()}]}
    ledger=RequestLedger(tmp_path)
    llm=JsonLLM([json.dumps(dict(status='edit',edits=[row]))]*2)
    for i in range(2):
        ledger.completion(llm,'edit',purpose='prd_edit')
        ledger.event(ledger.last_id,prd_edit_proposal=True,status='evidence_rejected',
                     rejection_kind='citation',duplicate_of='00000-prd_edit' if i else None)
    ledger.event('00002-prd_edit',purpose='prd_edit',prd_edit_proposal=True,status='evidence_rejected')
    stats=analyze_proposals(tmp_path,doc.items,log)
    assert stats['exact_rejected']==2 and stats['duplicates']==1
    assert stats['missing']==['00002-prd_edit']
    assert stats['rows'][0]['rejection_kind']=='citation' and stats['rows'][0]['exact'] is True
