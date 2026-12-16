"""Checks at the CLI, frozen input, evaluator and provenance boundaries."""
import json
from pathlib import Path
import shutil
import subprocess
import sys

import pytest

from config import BENCHMARKS
from conftest import completion
from provenance.code_index import index_tests
from provenance.loadability import Loadability
from provenance.prd import parse_items
from test_batch import batch_repo, execute, CODE
from test_repair import FakeLLM, GOOD, BAD

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'eval'))
from evaluate import unit_test_items
from provenance_report import targets


def test_six_project_schedule_finishes_each_project_before_next():
    tasks = ['37', '44', '29', '6', '11', '18']
    p = subprocess.run([sys.executable, str(ROOT / 'generate/run_batch.py'), '--study',
                        '--projects', *tasks, '--project-first', '--dry-run'],
                       text=True, capture_output=True)
    assert p.returncode == 0, p.stderr
    plan = json.loads(p.stdout)
    assert (plan['initials'], plan['trials'], plan['max_charged_repairs']) == (96, 384, 1440)
    stages = plan['stages']
    assert [s['projects'] for s in stages] == [[t] for t in tasks for _ in range(16)]
    assert len({s['run_name'] for s in stages}) == 96
    for i, stage in enumerate(stages):
        assert stage['feedback_level'] == i % 4
        assert stage['seeds'] == [42] and stage['iters'] == 1
        assert stage['max_repairs'] == (5 if i % 4 else 0)
        if i % 4:
            assert stage['shared_initial'] == stages[i-i%4]['run_name']


def test_project_reports_are_available_if_a_later_project_fails(batch_repo, endpoint):
    repo, env = batch_repo
    with (repo/'generate/config.py').open('a') as config:
        config.write('\nBENCHMARKS["44"]["interface"] = "calculator\\n  add(a,b)"\n')
    with endpoint([(200, completion(CODE)), (400, {'error': {'message': 'stop second project'}})]) as (url, _):
        env['LMSTUDIO_API_BASE'] = url
        p = execute(repo, env, '--study', '--project-first', '--models', 'Qwen3-Coder-30B',
                    '--projects', '44', '37', '--pipeline', 'direct', '--prd', 'vanilla',
                    cli_defaults=True)
    assert p.returncode != 0
    folder = repo/'output/studies/fixture'
    assert (folder/'projects/44/report.json').is_file(), p.stderr + p.stdout[-1000:]
    report = json.loads((folder/'projects/44/report.json').read_text())
    assert [r['final_passed'] for r in report['trials']] == [1, 1, 1, 1]
    assert not (folder/'report.json').exists()
    assert json.loads((folder/'status.json').read_text())['completed_projects'] == ['44']


@pytest.mark.parametrize('task, count, sections, targets_per_variant', [
    ('6', 8, 37, [6, 4, 5]), ('11', 6, 11, [2, 2, 2]), ('18', 15, 9, [15, 15, 15])])
def test_real_project_kg_inputs_and_offline_targets(task, count, sections, targets_per_variant, tmp_path):
    folder = ROOT/'benchmark'/task
    items = unit_test_items(task)
    nodes = index_tests(folder/'evaluation/tests')
    assert len(items) == count
    assert all(nodes.get(cmd.split()[1]) for _, cmds in items for cmd in cmds)
    vanilla = parse_items((folder/'vanilla_PRD.md').read_text())
    assert len(vanilla) == sections
    if task == '11':
        assert [i.section for i in vanilla] == ['2.1']*6 + ['2.2']*2 + ['2.3']*2 + ['2.4']
    for defect, expected in zip(('unambiguous', 'complete', 'consistent'), targets_per_variant):
        name = defect + '_defect'
        text = (folder/f'{name}_PRD.md').read_text()
        (tmp_path/'inputs.json').write_text(json.dumps({'prd': text}))
        gold, deleted = targets(folder.parent, tmp_path, {'task': task, 'prd': name})
        assert len(set(gold) | deleted) == expected
        assert set(gold) | deleted <= {m for m, _ in items}
        assert all(i <= sections for ids in gold.values() for i in ids)


@pytest.mark.parametrize('task, packages', [
    ('6', ['pandas', 'numpy', 'openpyxl']), ('18', ['numpy']), ('11', [])])
def test_project_allowlist_is_frozen_through_retry_and_repairs(task, packages, tiny_benchmark, tmp_path, monkeypatch):
    import generate
    import initial
    assert task in BENCHMARKS
    monkeypatch.setitem(BENCHMARKS[task], 'interface', 'calculator\n  add(a,b)')
    source = tiny_benchmark/task
    shutil.copytree(tiny_benchmark/'37', source)
    prd = (source/'vanilla_PRD.md').read_text()
    folder = tmp_path/'control'/'trial'
    model = FakeLLM(['invalid', BAD])
    base = generate.run_once(model, task, prd, False, folder, feedback_level=0, neutral_initial=True)
    frozen = json.loads((folder/'inputs.json').read_text())
    assert frozen.get('allowed_packages', []) == packages
    choice = initial._validate(folder, base, source)
    repair = FakeLLM([GOOD])
    arm = generate.run_once(repair, task, prd, False, tmp_path/'arm', feedback_level=1, paired=choice)
    assert arm['final_passed'] == 1 and len(model.prompts) == 2 and len(repair.prompts) == 1
    for prompt in model.prompts + repair.prompts:
        rules = prompt.split('<PRD>')[0]
        assert ('using only the standard library.' in rules) == (not packages)
        for lib in ('pandas', 'numpy', 'openpyxl'):
            assert (lib in rules) == (lib in packages)
    monkeypatch.setitem(BENCHMARKS[task], 'packages', ['changed'])
    with pytest.raises(ValueError, match='Incompatible baseline inputs'):
        initial._validate(folder, base, source)


def test_missing_package_stops_before_model_load(batch_repo, endpoint):
    repo, env = batch_repo
    shutil.copytree(repo/'benchmark/37', repo/'benchmark/6')
    (repo/'generate/pandas.py').write_text('raise ImportError("broken package")\n')
    with endpoint([(200, completion(CODE))]) as (url, _):
        env['LMSTUDIO_API_BASE'] = url
        proc = execute(repo, env, '--study', '--project-first', '--projects', '37', '6',
                       '--prd', 'vanilla', cli_defaults=True)
    assert proc.returncode != 0 and 'pandas' in proc.stderr
    assert not Path(env['FIXTURE_EVENTS']).exists() and not (repo/'output').exists()


@pytest.mark.parametrize('task,file,source,expected', [
    ('11', 'utils.py', 'from .helpers import f', 'relative_import'),
    ('18', 'model/LU.py', 'def wrong(): pass', 'public_export'),
    ('18', 'utils/auxiliary.py', 'def print_array(A): pass', 'public_export')])
def test_kg_connects_public_module_paths(task, file, source, expected, tmp_path):
    assert task in BENCHMARKS
    path = tmp_path/file
    path.parent.mkdir(exist_ok=True)
    path.write_text(source)
    loader = Loadability({file: path}, BENCHMARKS[task]['interface'].splitlines())
    links = loader.links([{'message': f'src/{file}:1: ImportError'}], {'import_error'})
    assert any(f['kind'] == expected for l in links for f in l['findings'])
