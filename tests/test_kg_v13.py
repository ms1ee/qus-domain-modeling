"""Regression cases for trace, rank, scope and evidence boundaries."""
from copy import deepcopy
import json

import pytest

from kg.editing import build_edit_context, validate_edit
from kg.extract import extract_structure
from kg.graph import build_graph
from kg.ranking import diagnose
from kg.schema import EvidenceError
from kg.sources import build_registry, index_prd
from repair import evaluation


def test_replay_observes_only_executed_production_functions(tmp_path):
    from kg.runtime import collect_runtime, apply_runtime
    src, tests = tmp_path/'src', tmp_path/'evaluation'
    src.mkdir()
    tests.mkdir()
    (src/'lib.py').write_text('def actual():\n    return 1\ndef unused():\n    return 2\n')
    (tests/'test_x.py').write_text(
        'import os,sys\nsys.path.insert(0,os.path.join(os.path.dirname(__file__),"..","src"))\n'
        'import lib\ndef test_run():\n    assert getattr(lib, "actual")() == 91715\n')
    cmd = 'pytest evaluation/test_x.py::test_run'
    structure = extract_structure(src, tests, {'m':[cmd], 'n':[cmd]})
    case = evaluation.run_case(tmp_path, cmd, tmp_path/'official')
    assert case['status'] == 'fail'
    val = {'source_hash':structure.source_hash,
           'items':{m:{'status':'fail','cases':[case]} for m in ('m','n')}}
    before = deepcopy(val)
    record = collect_runtime(structure, val, src, tests, tmp_path/'logs')
    assert len(record['commands']) == 1
    assert val == before and '91715' not in json.dumps(record)
    apply_runtime(structure, record)
    info = structure.metrics['m']
    assert info['runtime_targets'] == ['lib.actual']
    assert info['runtime_lines'] == {'lib.actual':[2]}
    assert structure.metrics['n']['runtime_targets'] == ['lib.actual']
    doc=index_prd('Do the job.',revision_id=0)
    links=[{'kind':'implements','requirement_id':'R0001','symbol_id':'lib.actual',
            'concept':'job','code_quote':'return 1','prd_quote':doc.text}]
    diag=diagnose(build_graph(doc,structure,'',links),val)
    assert diag.rows['R0001']['ef']==2 and all(p['method']=='runtime' for p in diag.paths)
    assert all(p['lines']==[2] for p in diag.paths)
    bad=deepcopy(record)
    next(iter(bad['commands'].values()))['status']='replay_mismatch'
    apply_runtime(structure,bad)
    assert not diagnose(build_graph(doc,structure,'',links),val).selected
    with pytest.raises(ValueError):
        apply_runtime(structure, {**record, 'source_hash':'different'})
    val['items']['n']['cases'] = [{**case,'status':'error'}]
    record = collect_runtime(structure, val, src, tests, tmp_path/'other')
    apply_runtime(structure, record)
    assert not structure.metrics['n'].get('runtime_targets')


def make_chain(tmp_path):
    from kg.schema import Structure
    p = tmp_path/'req.md'
    p.write_text('First.\n\nUse 10 km.\n\nUse 20 km.\n\nUse 30 km.\n\nExtra.')
    reg = build_registry(p, 'def distance(): ...', None)
    doc = index_prd(p.read_text(), revision_id=0)
    a,b,c,d,e = doc.items
    s = Structure({'f':{'id':'f','kind':'function','text':'return 1'}}, [],
                  {'1':{'test_ids':['test:x'],'targets':['f'],'resolved':True}}, [], 'hash')
    links = [{'kind':'implements','requirement_id':r,'symbol_id':'f','concept':'rule',
              'code_quote':'return 1','prd_quote':doc.items[r]['text']} for r in (a,b)]
    links += [{'kind':'conflict','requirement_id':x,'other_requirement_id':y,
               'prd_quote':doc.items[x]['text'],'other_quote':doc.items[y]['text']}
              for x,y in [(b,c),(d,c),(d,e)]]
    val = {'source_hash':'hash','items':{'1':{'status':'fail','cases':[{'status':'fail'}]}}}
    diag = diagnose(build_graph(doc,s,'',links),val,top_k=1)
    ctx = build_edit_context(document=doc,registry=reg,diagnostic=diag,validation=val,
                             history=[],artifacts={})
    return doc,reg,diag,ctx


def test_two_hops_retrieved_only_one_editable_and_secondary_priority(tmp_path):
    doc,reg,diag,ctx = make_chain(tmp_path)
    a,b,c,d,e = doc.items
    assert diag.rows[b]['rank'] == diag.rows[a]['rank'] == 1
    assert list(ctx['selected_items']) == [b,a,c]
    assert set(ctx['reference_items']) == {d}
    assert {edge['hop'] for edge in ctx['conflict_evidence']} == {1,2}
    with pytest.raises(EvidenceError,match='not selected'):
        validate_edit({'status':'edit','expected_prd_hash':doc.sha256,'edits':[
            {'op':'replace_item','target_id':d,'new_text':'Use 10 km.',
             'citations':doc.items[b]['citations']}]},document=doc,registry=reg,
            diagnostic=diag,seen_prd_hashes=set())


def test_require_specific_corroboration_for_conflicting_numbers(tmp_path):
    from kg.support import audit_citations
    doc,reg,diag,ctx = make_chain(tmp_path)
    a,b,c,d,e = doc.items
    assert len(ctx['root_authorities'][0]['excerpts']) == len(doc.items)
    edit = {'op':'replace_item','target_id':b,'new_text':'Use 20 km.',
            'citations':doc.items[c]['citations']}
    with pytest.raises(EvidenceError,match='corroboration'):
        audit_citations([edit], doc, ctx)
    edit['citations'] = [{**doc.items[c]['citations'][0],'claim':'Use 999 km.'}]
    with pytest.raises(EvidenceError,match='numeric'):
        audit_citations([edit], doc, ctx)
    edit['citations'][0]['claim'] = 'Use 20 km to match the generated code.'
    with pytest.raises(EvidenceError,match='implementation'):
        audit_citations([edit], doc, ctx)


def test_verifier_checks_support_and_counterevidence_before_accepting():
    from kg.support import support_confirmed
    evidence={'citation_ids_in_order':['E0004','E0005'],'opposing_clauses':{'R0002':'Other'}}
    c={'verdict':'supported','change_kind':'correction','reason':'Explicit examples.',
       'supporting_ids':['E0005','E0004'],'checked_conflicts':['R0002'],'consistent':True}
    assert support_confirmed(c,evidence)
    for patch in [{'checked_conflicts':[]},{'consistent':False},{'supporting_ids':['E0005']},
                  {'supporting_ids':['E0005','E0006']},{'verdict':'uncertain'}]:
        assert not support_confirmed({**c,**patch},evidence)


def test_conflict_with_root_rule_and_separate_example_is_reviewable(tmp_path):
    from kg.support import audit_citations
    file=tmp_path/'prd'
    file.write_text('Use 10 km, e.g., 32-52 km, 52-72 km.\n\nUse 20 km.')
    doc=index_prd(file.read_text(),revision_id=0)
    registry=build_registry(file,'def fare(distance): ...',None)
    from kg.editing import _authority_view
    context={'root_authorities':_authority_view(registry,''),
             'conflict_evidence':[{'requirement_id':'R0001','other_requirement_id':'R0002'}]}
    citations=[i['citations'][0] for i in doc.items.values()]
    edit={'op':'replace_item','target_id':'R0001','new_text':doc.text.split('\n')[0].replace('10','20'),
          'citations':citations}
    assert audit_citations([edit],doc,context)[0]['citation_ids_in_order']==['E0001','E0002']
    # The worked example supports a 20 km step, not a change from 20 to 10.
    with pytest.raises(EvidenceError,match='corroboration'):
        audit_citations([{**edit,'target_id':'R0002','new_text':'Use 10 km.'}],doc,context)
    cropped={**citations[0],'quote':'10','start':4,'end':6,'claim':'10'}
    with pytest.raises(EvidenceError,match='excerpt'):
        audit_citations([{**edit,'citations':[cropped]}],doc,context)


def test_after_batch_metrics_distinguish_lost_items_and_deleted_clauses():
    from kg.analysis import compare_scores, location_metrics
    def score(a,b,c):
        return {'items':{'1':{'status':a,'cases':[{'status':a}]},
                         '2':{'status':b,'cases':[{'status':b},{'status':c}]}}}
    diff=compare_scores(score('fail','pass','pass'),score('pass','fail','fail'))
    assert diff['gained']==['1'] and diff['lost']==['2']
    assert diff['commands_passed']==1 and diff['commands_total']==3
    initial=index_prd('First.\n\nBad.\n\nOther.',revision_id=0).items
    final=index_prd('Changed.\n\nFixed.\n\nOther.',revision_id=1).items
    ranking={'selected':['R0001'],'conflict_partners':['R0002'],'rows':{
        'R0001':{'rank':1},'R0002':{'rank':2}}}
    log={'edits':[{'original':'Fixed.','modified':'Bad.'},{'original':'Lost.','modified':None}]}
    stats=location_metrics(initial,final,ranking,log)
    assert stats['unmapped_count']==1 and stats['injected_count']==2
    assert stats['editable_precision']==0.5 and stats['editable_recall']==1.0
    assert stats['exact_restored']==['R0002'] and stats['other_changes']==['R0001']
    assert location_metrics(initial,initial,ranking,None)['editable_precision'] is None


def test_posthoc_summary_does_not_trigger_model_calls_or_mutate_scores(tmp_path,tiny_benchmark):
    from kg.analysis import analyze_trial
    from test_kg_controller import trial, responses
    from artifacts import snapshot_hashes
    prd=(tiny_benchmark/'44/vanilla_PRD.md').read_text()
    llm,root,state=trial(tmp_path,tiny_benchmark,responses(prd))
    snapshot=snapshot_hashes(root)
    count=len(llm.prompts)
    report=analyze_trial(root,tiny_benchmark/'44')
    assert report['final']['gained']==['1.1'] and report['final']['commands_passed']==1
    assert len(llm.prompts)==count and snapshot==snapshot_hashes(root)
    assert report['final']['fare'] is None
