"""Checks for source-only candidate retrieval, editor retries and reporting."""
from copy import deepcopy
import json
import pytest

from kg.analysis import failure_signals, location_metrics
from kg.candidates import conflict_candidates
from kg.editing import _authority_view, resolve_edit_citations, EditFormatError
from kg.pair_protocol import MAPPING_RULES, validate_assessment
from kg.sources import index_prd, build_registry
from kg.schema import EvidenceError
from kg.support import audit_citations
from test_kg_editing import edit_fixture
from test_kg_v14 import run_editor, check
from test_kg_structured_assessment import mapping_row


@pytest.mark.parametrize('op', ['store','retrieve','initialize','update'])
def test_mapping_operation_vocabulary_does_not_decide_alignment(op):
    row = mapping_row()
    row['code_job']['operation'] = op
    row['operation_relation'] = 'uncertain'
    row['data_relation'] = 'same'
    result = validate_assessment({'assessments':[row]}, {'candidate_id':'M0001'}, 'kg_link')
    assert op in MAPPING_RULES and result['verdict']=='uncertain'


def test_parent_and_unit_compatible_example_without_shared_words():
    doc=index_prd('# Limits\n- Exact thresholds belong to the higher band:\n'
                  '  - 40 km costs 8 credits.\n  - 55 km costs 9 credits.\n'
                  '- At 40-55 kilometers pay the next price.\n'
                  '# Inventory\n- 40 hours of availability.',revision_id=0)
    cand=conflict_candidates(doc)
    pairs={(x['requirement_id'],x['other_requirement_id']):x for x in cand['candidates']}
    for child in ['R0003','R0004']:
        assert 'rule_example' in pairs['R0002',child]['origins']
        assert 'numeric_scope' in pairs[child,'R0005']['origins']
    assert not any('R0007' in p for p in pairs)
    assert not any('verdict' in x for x in pairs.values())


def test_pricing_context_uses_ranges_not_just_equal_prices():
    from kg.candidates import rule_context
    doc=index_prd('# Plan\n- 5-10 km: 2 yuan.\n- 20-30 km: 2 yuan.\n'
                  '- Each boundary belongs to the next tier.\n  - 10 kilometers costs 2 yuan.\n'
                  '  - 30 kilometers costs 2 yuan.',revision_id=0)
    pairs={(r['requirement_id'],r['other_requirement_id']):r for r in conflict_candidates(doc)['candidates']}
    pair=pairs['R0004','R0005']
    assert [i['id'] for i in rule_context(doc,pair)]==['R0002']
    assert 'numeric_scope' not in pairs.get(('R0003','R0005'),{}).get('origins',[])


def test_conflict_partner_finds_original_worked_example_without_editing_two_hop(tmp_path):
    from kg.evidence import evidence_candidates
    p=tmp_path/'doc'
    p.write_text('- Start billing over 40 km.\n- Repeat every 7 km, e.g., 40-55 km and 55-70 km.\n'
                 '- Repeat every 15 kilometers.')
    doc=index_prd(p.read_text(),revision_id=0)
    a,b,c=doc.items
    ctx={'selected_items':{r:doc.items[r] for r in (a,b)},'reference_items':{c:doc.items[c]},
         'conflict_evidence':[{'requirement_id':a,'other_requirement_id':b,'hop':1},
                              {'requirement_id':b,'other_requirement_id':c,'hop':2}],
         'root_authorities':_authority_view(build_registry(p,'unrelated',None),''),
         'diagnostic_artifacts':{'code':'UNTRUSTED'},'validation':{'message':'GOLD'}}
    # Source anchors, not matching R/E numbers, must drive the lookup.
    ctx['root_authorities'][0]['excerpts'][1]['evidence_id']='E0100'
    saved=deepcopy(ctx)
    hints=evidence_candidates(ctx)
    assert saved==ctx and c not in hints
    assert hints[b]['clauses'][c]==['E0003'] and hints[b]['clauses'][b]==['E0100']
    assert hints[b]['worked_examples']['E0100']==['40-55 km','55-70 km']
    assert all(v not in json.dumps(hints) for v in ('UNTRUSTED','GOLD'))
    edit={'op':'replace_item','target_id':b,'new_text':doc.items[b]['text'].replace('7 km','15 km'),
          'citations':doc.items[c]['citations']}
    with pytest.raises(EvidenceError,match='corroboration'):
        audit_citations([edit],doc,ctx)
    edit['citations'] += [{**doc.items[b]['citations'][0],'claim':'Examples span 40-55 and 55-70 km.'}]
    assert audit_citations([edit],doc,ctx)[0]['citation_ids_in_order']==['E0003','E0100']


def test_placeholder_precheck_and_history_go_only_to_this_editor(tmp_path):
    *_,p=edit_fixture(tmp_path)
    bad=deepcopy(p)
    bad['edits'][0]['citations'][0]['claim']='the changed claim this citation supports'
    with pytest.raises(EditFormatError,match='claim'):
        resolve_edit_citations(bad,{})
    other=deepcopy(p)
    other['edits'][0]['citations']=[{'evidence_id':'E9999','claim':'sum'}]
    result,llm,_,stats=run_editor(tmp_path,[json.dumps(bad),json.dumps(other),json.dumps(p),check()],2)
    assert result.accepted and stats['prd_verify_request_count']==1
    assert 'rejection_history' not in llm.prompts[0]
    assert all(s in llm.prompts[2] for s in ['rejection_history','E9999','placeholder','new_text'])
    assert 'rejection_history' not in llm.prompts[3]


def test_verifier_pairs_each_id_with_its_own_root_not_the_claim():
    from kg.compact import compact_verification
    from kg.schema import digest
    root='Width 6.\nWidth 8.'
    quotes=['Width 8.', 'Width 6.']
    data={'current_prd':root,'root_authorities':[{'source_id':'prd:initial','sha256':digest(root),
          'excerpts':[{'start':0,'end':len(root),'quote':root}]}],
          'edits':[{'citations':[{'source_id':'prd:initial','sha256':digest(root),'start':root.index(q),
              'end':root.index(q)+len(q),'quote':q,'claim':'unverified summary'} for q in quotes]}],
          'evidence_review':[{'citation_ids_in_order':['E0020','E0005'],'opposing_clauses':{'R0001':quotes[0]}}]}
    result=compact_verification(data)
    refs=result['edits'][0]['citations']
    assert {entry['evidence_id']:entry['quote'] for entry in refs}=={'E0005':'Width 6.','E0020':'Width 8.'}
    assert 'evidence_id' not in data['edits'][0]['citations'][0]
    assert result['conflicts_to_check']==[{'index':0,'requirement_id':'R0001','text':'Width 8.'}]
    assert 'checked_conflicts' not in result


def test_retry_shows_only_search_leads_for_rejected_target():
    from kg.editing import _correction
    raw={'edits':[{'target_id':'R7000','new_text':'Value','citations':[{'evidence_id':'E0001'}]}]}
    hints={'R7000':{'worked_examples':{'E0100':['40-55 km']}},
           'R8000':{'worked_examples':{'E0004':['88-90 km']}}}
    feedback=_correction(0,raw,'Conflict requires independent corroboration for the changed rule',
                         [],'citation',hints=hints)
    assert 'E0100' in feedback and '40-55 km' in feedback and 'E0004' not in feedback
    assert raw['edits'][0]['citations']==[{'evidence_id':'E0001'}]


def test_failed_verifier_id_coverage_is_diagnosed_and_never_filled_by_runner(tmp_path):
    *_,p=edit_fixture(tmp_path)
    verdict=json.loads(check())
    verdict['checks'][0]['supporting_ids']=[]
    result,llm,_,_=run_editor(tmp_path,[json.dumps(p),json.dumps(verdict),json.dumps(verdict),
                                         '{"status":"no_supported_edit"}'],1)
    assert not result.accepted
    assert 'supporting_ids' in llm.prompts[-1]
    assert json.loads((tmp_path/'edits/semantic-audit-0.json').read_text())[0]['supporting_ids']==[]


def test_overflow_retains_all_targets_paths_claims_and_exact_authorities(tmp_path):
    from types import SimpleNamespace
    from kg.editing import prepare_edit_request, EDIT_RULES
    from test_kg_compact import sample
    doc,_,_,_,ctx=sample(tmp_path)
    comparison=ctx['conflict_evidence'][0]['pair_assessment']['comparisons'][0]
    comparison.update(reason='Preserve this condition',verdict='conflict',protocol='x'*4000)
    seen=[]
    def preflight(prompt):
        seen.append(prompt)
        return {'tokens':30000 if 'x'*4000 in prompt else 1000,'runtime':{'context_length':32768}}
    llm=SimpleNamespace(runtime=SimpleNamespace(preflight=preflight))
    prompt=prepare_edit_request(llm,ctx,'',tmp_path/'audit.json')
    data=json.loads(prompt[len(EDIT_RULES):])
    assert data['conflict_evidence'][0]['pair_assessment']['comparisons'][0]['reason']==comparison['reason']
    assert data['paths'] and data['evidence_candidates']
    assert list(data['selected_items'])==list(ctx['selected_items'])
    roots={part['evidence_id']:part.get('quote') for part in data['root_authorities'][0]['excerpts']}
    def expand(part):
        if isinstance(part,str):
            return part
        if 'item_id' in part:
            return data['selected_items'][part['item_id']]['text']
        return roots[part['root_evidence_id']]
    assert ''.join(map(expand,data['current_prd']))==doc.text
    assert json.loads((tmp_path/'audit.json').read_text())['reduced_metadata']


def test_import_in_generated_module_and_environment_blockers_are_separate():
    def failed(message):
        return {'status':'fail','cases':[{'status':'fail','message':message}]}
    msg='src/service.py:7: in <module>\n  from .models import X\nE   ImportError: attempted relative import with no known parent package'
    data={'items':{'1':failed(msg),'2':failed("ModuleNotFoundError: No module named 'plugin'"),
                   '3':failed('AssertionError'),'4':failed(msg.replace('src/','evaluation/tests/'))}}
    r=failure_signals(data,'',{'target_metrics':list('1234')})
    assert r['implementation']==['1'] and r['blocked']==['1','2','4']
    assert r['possible_requirement']==['3']
    assert r['implementation_reasons']=={'1':['invalid_relative_import']}


def test_posthoc_f1_is_not_defined_without_mapped_labels():
    before={'a':{'text':'bad'},'b':{'text':'other'}}
    inj={'edits':[{'modified':'bad','original':'fixed'}, {'modified':'','original':'lost'}]}
    ranking={'selected':['b'],'conflict_partners':['a']}
    result=location_metrics(before,{'a':{'text':'fixed'},'b':before['b']},ranking,inj)
    assert result['selected_f1']==0 and result['editable_f1']==pytest.approx(2/3)
    assert result['exact_restored_rate']==1 and result['unmapped_count']==1
    assert location_metrics(before,before,ranking,None)['retrieved_f1'] is None


def test_editor_order_keeps_global_ochiai_and_admitted_set():
    from kg.graph import build_graph
    from kg.ranking import diagnose
    from kg.schema import Structure
    doc=index_prd('- Overall.\n- Charge every 3 months.\n- Charge every 5 months.',revision_id=0)
    a,b,c=doc.items
    structure=Structure({s:{'module':s,'text':'pass','kind':'function'} for s in ('x','y')},[],
        {m:{'test_ids':['test:'+m],'targets':[s],'resolved':True} for m,s in zip('123','xxy')},[],'hash')
    links=[{'kind':'implements','concept':r+s,'requirement_id':r,'symbol_id':s,
            'prd_quote':doc.items[r]['text'],'code_quote':'pass'} for r,s in [(a,'x'),(a,'y'),(b,'y')]]
    links.append({'kind':'conflict','requirement_id':b,'other_requirement_id':c,
                  'prd_quote':doc.items[b]['text'],'other_quote':doc.items[c]['text']})
    results={'source_hash':'hash','items':{m:{'status':'fail','cases':[{'status':'fail'}]} for m in '123'}}
    graph=build_graph(doc,structure,'',links)
    before=diagnose(graph,results,top_k=1,editor_priority=False)
    new=diagnose(graph,results,top_k=1)
    assert new.selected==before.selected==[a,b] and new.conflict_partners==before.conflict_partners==[c]
    assert new.rows[b]['priority']==1 and new.rows[b]['rank']==2 and before.rows[b]['priority']==2
    for r in doc.items:
        for key in ('rank','score','ef','ep','nf'):
            assert new.rows[r][key]==before.rows[r][key]
