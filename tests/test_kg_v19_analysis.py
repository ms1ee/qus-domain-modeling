"""Post-trial diagnostics never feed the generation or the benchmark score."""
import csv
import json
import pytest
from config import BENCHMARKS
from test_kg_controller import trial
from test_kg_v19 import partial_replies


def inspect(src, task='44'):
    from kg.contracts import inspect_interface
    return inspect_interface(src, task, BENCHMARKS[task]['interface'])


def test_interface_checks_are_static_and_report_missing_members(tmp_path):
    (tmp_path/'pathfinding.py').write_text('from .models import Edge\nclass ShortestPath:\n'
        '    def __init__(self): self.dist_to={}\n'
        '    def path_with_edges(self, target): raise RuntimeError\n')
    (tmp_path/'fare_calculator.py').write_text('raise RuntimeError("never execute")\n'
        'def Sum_money(): pass\n')
    (tmp_path/'data_loader.py').write_text('import pathlib\nDATA_FILE_PATH = '
        'pathlib.Path(__file__).resolve().parents[1] / "subway_data.json"\n')
    result=inspect(tmp_path)
    details={c['name']:c for c in result['checks']}
    assert details['pathfinding']['reason']=='invalid_relative_import'
    assert details['pathfinding.ShortestPath.dist_to']['status']=='matched'
    assert details['pathfinding.ShortestPath.get_transfer_count']['reason']=='missing_method'
    assert details['models']['reason']=='missing_module'
    assert details['fare_calculator.Sum_money']['reason']=='incompatible_arity'
    assert details['data_loader.DATA_FILE_PATH']['reason']=='wrong_data_path'
    assert result['total']==result['matched']+result['failed']+result['unknown']
    assert result['rate']==result['matched']/(result['matched']+result['failed'])


@pytest.mark.parametrize('expr,expected',[
    ("os.path.join(os.path.dirname(__file__), 'subway_data.json')",'matched'),
    ("Path(__file__).resolve().parent / 'subway_data.json'",'matched'),
    ("'subway_data.json'",'failed'),("build_path()",'unknown')])
def test_data_path_is_conservative(tmp_path,expr,expected):
    (tmp_path/'data_loader.py').write_text('import os\nfrom pathlib import Path\nDATA_FILE_PATH='+expr)
    checks={row['name']:row for row in inspect(tmp_path)['checks']}
    assert checks['data_loader.DATA_FILE_PATH']['status']==expected


def test_other_interfaces_and_indirect_declarations(tmp_path):
    from kg.contracts import inspect_interface
    (tmp_path/'rider.py').write_text('from .order import Order\nclass Rider(Base):\n    pass\n')
    (tmp_path/'order.py').write_text('from other import find_best_rider_for_order\n')
    checks={row['name']:row for row in inspect(tmp_path,'29')['checks']}
    assert checks['rider']['status']=='failed' and checks['rider.Rider.move']['status']=='unknown'
    assert checks['order.find_best_rider_for_order']['status']=='unknown'
    package=tmp_path/'lottery_system/services'
    package.mkdir(parents=True)
    (package/'list_manager.py').write_text('from ..models import User\nclass ListManager: pass\n')
    rows={row['name']:row for row in inspect(tmp_path,'37')['checks']}
    assert rows['lottery_system.services.list_manager']['status']=='matched'
    assert rows['lottery_system.services.list_manager.ListManager.load_default_list']['status']=='failed'
    assert inspect_interface(tmp_path,'37','unrelated contract')['rate'] is None


def test_target_and_unrelated_denominators_only_from_unambiguous_metadata():
    from kg.analysis import impact_metrics
    def score(*passed):
        return {'items':{k:{'status':'pass' if k in passed else 'fail'} for k in 'abcde'}}
    old,new=score('c','d','e'),score('b','d','e')
    mapping={'R1':{'target_metrics':['a','b','e']},'R2':{'target_metrics':['b']}}
    stats=impact_metrics(old,new,['R1','R2'],mapping)
    assert stats['target_failed_initial']==2 and stats['target_fixed']==['b']
    assert stats['target_fix_rate']==.5
    assert stats['unrelated_passed_initial']==2 and stats['unrelated_lost']==['c']
    assert stats['unrelated_regression_rate']==.5
    for ids in ([],['R9'],['R1','R9']):
        assert impact_metrics(old,new,ids,mapping)['target_fix_rate'] is None
    assert impact_metrics(old,new,['R1'],{'R1':{'target_metrics':['X']}})['unrelated_regression_rate'] is None


def test_exact_and_traceable_denominators_and_tied_ranks():
    from kg.analysis import location_metrics
    initial={k:{'text':k} for k in 'abcde'}
    edited={**initial,'a':{'text':'a fixed'},'e':{'text':'e other'}}
    log={'edits':[dict(original=k+' fixed',modified=k,target_metrics=[k] if k!='d' else []) for k in 'abcd']}
    ranking={'selected':['a','b'],'observations':{k:dict(status=s,usable=k!='b')
                   for k,s in zip('abc',['fail','fail','pass'])},
             'rows':{'a':{'rank':1},'b':{'rank':1},'c':{'rank':4}}}
    result=location_metrics(initial,edited,ranking,log)
    assert result['with_target_count']==3 and result['failed_target_count']==2
    assert result['usable_failed_target_count']==1 and result['editable_usable_failed_recall']==1
    assert result['top1_hits']==2 and result['top3_hits']==2 and result['top5_hits']==3
    assert result['exact_repair_precision']==.5 and result['exact_repair_recall']==.25
    assert location_metrics(initial,initial,None,None)['exact_repair_precision'] is None


def test_repair_cost_excludes_initial_and_preserves_missing_usage():
    from kg.analysis import repair_cost
    first=dict(request_end=1,finished_at='2026-12-15T00:01:00+00:00')
    end=dict(request_end=3,finished_at='2026-12-15T00:02:00+00:00')
    entries=[{'usage':dict(input_tokens=i,output_tokens=i+1)} for i in (99,1,2)]
    stats=repair_cost(entries,first,end,2)
    assert stats['requests']==2 and stats['total_tokens']==8 and stats['seconds']==60
    assert stats['tokens_per_fix']==4 and stats['seconds_per_fix']==30
    entries[2]['usage']=None
    stats=repair_cost(entries,first,end,0)
    assert stats['total_tokens'] is None and stats['total_tokens_known']==3
    assert stats['tokens_per_fix'] is None and stats['seconds_per_fix'] is None
    assert repair_cost(entries,{},end,1)['requests'] is None


def test_revision_analysis_export_includes_candidate_and_all_spent_requests(tmp_path,tiny_benchmark):
    from kg.analysis import analyze_batch
    import shutil
    replies=partial_replies((tiny_benchmark/'44/vanilla_PRD.md').read_text())
    _,root,state=trial(tmp_path,tiny_benchmark,replies,regeneration_scope='affected')
    trial_dir=tmp_path/'output'/'fixture'/'test'/'example'
    shutil.copytree(root,trial_dir)
    if tiny_benchmark!=tmp_path/'benchmark':
        shutil.copytree(tiny_benchmark,tmp_path/'benchmark')
    analyze_batch(tmp_path,tmp_path,{'models':['fixture'],'run_name':'test'})
    directory=tmp_path/'analysis'
    report=json.loads((directory/'metrics.json').read_text())[0]
    assert report['repair_cost']['requests']==5 and report['final']['repair_cost']['requests']==5
    assert report['final']['impact']['target_fix_rate'] is None
    rows=list(csv.DictReader((directory/'revisions.csv').read_text().splitlines()))
    assert len(rows)==2 and rows[1]['repair_requests']=='5' and 'interface_rate' in rows[0]
    assert 'citation_retry' in (directory/'proposals.csv').read_text().splitlines()[0]
