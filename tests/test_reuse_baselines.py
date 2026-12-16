"""Rerun only L3 where controls exist, including a fresh start for unrun projects."""
from pathlib import Path

from conftest import completion
from test_batch import batch_repo, execute
from test_provenance import artifact, benchmark
from test_repair import BAD, GOOD


def test_refresh_keeps_old_arms_and_creates_all_missing_arms(batch_repo, endpoint):
    repo, env = batch_repo
    for task in ('37', '44'):
        benchmark(repo/'benchmark', task)
    with (repo/'generate/config.py').open('a') as config:
        for task in ('37', '44'):
            config.write(f'\nBENCHMARKS["{task}"]["interface"] = "calculator\\n  add(a,b)"\n')
    args = ['--study', '--project-first', '--models', 'Qwen3-Coder-30B',
            '--pipeline', 'direct', '--prd', 'vanilla', '--projects']
    with endpoint([(200, completion(v)) for v in (BAD, GOOD, GOOD, GOOD)]) as (url, _):
        env['LMSTUDIO_API_BASE'] = url
        first = execute(repo, env, *args, '37', cli_defaults=True)
    assert first.returncode == 0, first.stdout + first.stderr
    saved = {f: f.read_bytes() for f in (repo/'output').rglob('run.json')}
    args += ['37', '44', '--reuse-baselines-from', 'fixture']
    with endpoint([(200, completion(v)) for v in (GOOD, BAD, GOOD, GOOD, GOOD)]) as (url, requests):
        env['LMSTUDIO_API_BASE'] = url
        result = execute(repo, env, *args, '--run-name', 'new', cli_defaults=True)
    assert result.returncode == 0, result.stdout[-1500:] + result.stderr
    assert len(requests) == 5
    assert '<Provenance>' in requests[0]['messages'][-1]['content']
    assert '<LatestValidation>' not in requests[1]['messages'][-1]['content']
    assert all(f.read_bytes() == data for f, data in saved.items())
    directory = repo/'output/studies/new'
    status = artifact(directory/'status.json')
    assert status['reused_batches'] == [f'fixture_t37_p0_l{l}' for l in range(3)]
    assert status['completed_projects'] == ['37', '44'] and len(status['completed']) == 8
    rows = artifact(directory/'report.json')['trials']
    assert [r['batch'] for r in rows] == [
        'fixture_t37_p0_l0', 'fixture_t37_p0_l1', 'fixture_t37_p0_l2', 'new_t37_p0_l3',
        'new_t44_p0_l0', 'new_t44_p0_l1', 'new_t44_p0_l2', 'new_t44_p0_l3']
    assert len({r['common_source'] for r in rows[:4]}) == 1
    assert len(artifact(directory/'projects/37/report.json')['trials']) == 4
    # A corrupt control must not silently trigger regeneration or a new L3 request.
    folder = repo/'output/Qwen3-Coder-30B/fixture_t37_p0_l2/37-vanilla-direct-iter-0'
    (folder/'src/calculator.py').write_text('corrupt')
    events = Path(env['FIXTURE_EVENTS'])
    before = events.read_bytes()
    rejected = execute(repo, env, *args, '--run-name', 'bad', '--dry-run', cli_defaults=True)
    assert rejected.returncode != 0 and 'integrity' in rejected.stderr.lower()
    assert not (repo/'output/studies/bad').exists() and before == events.read_bytes()


def test_refresh_only_initial_reuses_l0_and_rebuilds_every_feedback_arm(batch_repo, endpoint):
    repo, env = batch_repo
    benchmark(repo/'benchmark', '37')
    with (repo/'generate/config.py').open('a') as config:
        config.write('\nBENCHMARKS["37"]["interface"] = "calculator\\n  add(a,b)"\n')
    args = ['--study', '--project-first', '--models', 'Qwen3-Coder-30B',
            '--pipeline', 'direct', '--prd', 'vanilla', '--projects', '37']
    with endpoint([(200, completion(v)) for v in (BAD, GOOD, GOOD, GOOD)]) as (url, _):
        env['LMSTUDIO_API_BASE'] = url
        first = execute(repo, env, *args, cli_defaults=True)
    assert first.returncode == 0, first.stdout[-500:] + first.stderr
    saved = {f: f.read_bytes() for f in (repo/'output').rglob('run.json')}
    with endpoint([(200, completion(GOOD))]*3) as (url, requests):
        env['LMSTUDIO_API_BASE'] = url
        result = execute(repo, env, *args, '--reuse-l0-from', 'fixture', '--run-name', 'new', cli_defaults=True)
    assert result.returncode == 0, result.stdout[-500:] + result.stderr
    assert len(requests) == 3
    assert all(f.read_bytes() == data for f, data in saved.items())
    directory = repo/'output/studies/new'
    plan = artifact(directory/'study.json')
    assert plan['reused_batches'] == ['fixture_t37_p0_l0']
    for arm in plan['stages'][1:]:
        assert arm['shared_initial'] == 'fixture_t37_p0_l0'
        assert arm['diagnostic_policy'] == plan['diagnostic_policy']
    assert [r['batch'] for r in artifact(directory/'report.json')['trials']] == [
        'fixture_t37_p0_l0', 'new_t37_p0_l1', 'new_t37_p0_l2', 'new_t37_p0_l3']
