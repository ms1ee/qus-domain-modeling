"""Post hoc ranking is a different question from passing tests."""
import json
import subprocess
import sys
from pathlib import Path

import pytest


def test_offline_ranking_separates_deletions_and_only_counts_new_graphs(tmp_path):
    root = tmp_path / 'benchmark/44'
    root.mkdir(parents=True)
    prd = '## 2. Rules\n- North\n- South\n- West\n'
    (root / 'complete_defect_PRD.md').write_text(prd)
    (root / 'complete_defect_log.json').write_text(json.dumps({'edits': [
        {'bullet': 1, 'section': '2', 'target_metrics': ['m2'], 'modified': ''},
        {'bullet': 3, 'section': '2', 'target_metrics': ['m1'], 'modified': '- South'}]}))
    trial = tmp_path / 'run'
    identity = {'feedback_level': 3, 'kg_policy': 'fixture', 'model': 'M', 'task': '44',
                'seed': 42, 'pipeline': 'direct', 'prd': 'complete_defect'}
    trial.mkdir()
    (trial / 'inputs.json').write_text(json.dumps({'prd': prd}))
    kg = {'validation_round': 0, 'source_hash': 'h', 'failing': [
        {'metric': 'm1', 'linked_items': [{'item': 1}, {'item': 2}], 'conflict_pairs': []},
        {'metric': 'm2', 'linked_items': [], 'conflict_pairs': []}]}
    rounds = [{'round': 0, 'active_source_hash': 'h', 'failed_items': {'m1': 'fail', 'm2': 'fail'}},
              {'round': 1, 'kg': {'built': True, 'validation_round': 0, 'source_hash': 'h'},
               'evaluation_executed': False, 'active_source_hash': 'h'},
              {'round': 2, 'kg': {'built': False, 'validation_round': 0, 'source_hash': 'h'},
               'evaluation_executed': True, 'failed_items': {'m2': 'fail'}, 'active_source_hash': 'x'}]
    (trial / 'run.json').write_text(json.dumps({'identity': identity, 'rounds': rounds, 'status': 'repair_limit'}))
    for n in (1, 2):
        dr = trial / f'rounds/{n:03d}'
        dr.mkdir(parents=True)
        (dr / 'kg.json').write_text(json.dumps(kg))
    cmd = [sys.executable, str(Path(__file__).parents[1] / 'eval/provenance_report.py'),
           str(trial), '--benchmark', str(root.parent)]
    result = subprocess.run(cmd, text=True, capture_output=True)
    assert result.returncode == 0, result.stderr
    row = json.loads(result.stdout)['trials'][0]
    assert row['ranked'] == 1 and row['deleted_only'] == 1
    assert row['hit@1'] == 0 and row['hit@3'] == 1 and row['mrr'] == .5
    assert row['precision@3'] == pytest.approx(1/3) and row['recall@3'] == 1
    assert row['item_repair_rate'] == .5
    assert row['precision@1'] == 0 and row['recall@5'] == 1
    assert row['flagged_targets'] == 0


def test_linked_only_hits_have_a_separate_denominator(tmp_path):
    sys.path.insert(0, str(Path(__file__).parents[1] / 'eval'))
    from provenance_report import score
    directory = tmp_path / '44'
    directory.mkdir()
    text = '## 2. Functions\n- Changed\n'
    (directory / 'consistent_defect_PRD.md').write_text(text)
    (directory / 'consistent_defect_log.json').write_text(json.dumps({'edits': [
        {'section': '2', 'bullet': 1, 'modified': '- Changed', 'target_metrics':['a','b']}]}))
    (tmp_path / 'inputs.json').write_text(json.dumps({'prd': text}))
    d = tmp_path / 'rounds/001'
    d.mkdir(parents=True)
    meta = {'validation_round':0, 'source_hash':'initial', 'built':True}
    (tmp_path / 'run.json').write_text(json.dumps({'identity': {'task':'44', 'prd':'consistent_defect',
        'feedback_level':3}, 'status':'repair_limit', 'rounds':[{'active_source_hash':'initial'},
        {'round':1, 'kg':meta, 'evaluation_executed':False}]}))
    (d/'kg.json').write_text(json.dumps({**meta, 'failing':[
        {'metric':'a', 'conflict_pairs':[], 'linked_items':[{'item':1}]},
        {'metric':'b', 'conflict_pairs':[], 'linked_items':[]}]}))
    stats = score(tmp_path, tmp_path)
    assert stats['ranked'] == 2 and stats['linked_ranked'] == 1
    for k in (1, 3, 5):
        assert stats[f'hit@{k}'] == .5 and stats[f'linked_hit@{k}'] == 1
