"""Paired Level 3 starts from a validated Level 2 *initial* evaluation only."""
import re
import sys
from pathlib import Path

import pytest

from conftest import completion
from test_batch import batch_repo, execute, DOMAIN
from test_provenance import benchmark, artifact
from test_repair import BAD, GOOD


def setup_prior(batch_repo, endpoint, pipeline='direct'):
    repo, env = batch_repo
    benchmark(repo / 'benchmark')
    texts = ([DOMAIN] if pipeline == 'modeling' else []) + ['invalid', BAD, GOOD]
    with endpoint([(200, completion(v)) for v in texts]) as (url, requests):
        env['LMSTUDIO_API_BASE'] = url
        result = execute(repo, env, '--projects', '44', '--models', 'Qwen3-Coder-30B',
                         '--pipeline', pipeline, '--feedback-level', '2', '--max-repairs', '1',
                         '--run-name', 'baseline')
    assert result.returncode == 0, result.stdout + result.stderr
    relative = Path('44-vanilla-' + pipeline + '-iter-0')
    prior = repo / 'output/Qwen3-Coder-30B/baseline' / relative
    assert artifact(prior / 'run.json')['initial_round'] == 1
    return prior


@pytest.mark.parametrize('pipeline', ['direct', 'modeling'])
def test_paired_reuse_evaluates_accepted_initial_without_inheriting_repairs(batch_repo, endpoint, pipeline):
    repo, env = batch_repo
    prior = setup_prior(batch_repo, endpoint, pipeline)
    init = artifact(prior / 'run.json')
    with endpoint([(200, completion(GOOD))]) as (url, requests):
        env['LMSTUDIO_API_BASE'] = url
        result = execute(repo, env, '--projects', '44', '--models', 'Qwen3-Coder-30B',
                         '--pipeline', pipeline, '--feedback-level', '3', '--max-repairs', '1')
    assert result.returncode == 0, result.stdout + result.stderr
    prompts = [r['messages'][-1]['content'] for r in requests]
    assert len(prompts) == 1 and 'return 0' in prompts[0] and 'return a+b' not in prompts[0]
    assert 'invalid' not in prompts[0] and 'SECRET_METRIC' not in prompts[0]
    assert '<Provenance>' in prompts[0]
    # The model sees the baseline's rejected initial attempt and virtual request numbers.
    # Local snapshots and charges still start at zero.
    prior_prompt = (prior / 'rounds/002/prompt.txt').read_text()
    assert re.sub(r'<Provenance>.*?</Provenance>\n\n', '', prompts[0], flags=re.S) == prior_prompt
    assert ('<DomainModel>' in prompts[0]) == (pipeline == 'modeling')
    trial = prior.parent.parent / 'fixture' / prior.name
    state = artifact(trial / 'run.json')
    summary = artifact(repo / 'output/batches/fixture/summary.json')[0]
    assert artifact(repo / 'output/batches/fixture/manifest.json')['test_timezone'] == 'UTC'
    assert summary['test_timezone'] == state['test_timezone'] == 'UTC'
    assert artifact(trial / 'result.json')['test_timezone'] == 'UTC'
    assert state['initial_round'] == 0 and state['rounds'][0]['source_hash'] == init['rounds'][1]['source_hash']
    assert state['initial_passed'] == 0 and state['final_passed'] == 2
    assert state['model_request_count'] == state['code_change_count'] == state['repairs_used'] == 1
    assert summary['evaluation_count'] == 2 and summary['modeling_request_count'] == 0
    assert summary['initial_mode'] == 'level2' and summary['initial_batch'] == 'baseline'
    assert summary['initial_source_round'] == 1
    assert summary['reused_input_tokens'] == sum(x['usage']['input_tokens'] for x in init['rounds'][:2]) + (
        init.get('modeling_usage', {}).get('input_tokens', 0))
    assert summary['input_tokens'] == state['rounds'][1]['usage']['input_tokens']
    assert artifact(trial / 'rounds/000/validation.json')['feedback_level'] == 3
    assert artifact(trial / 'rounds/001/kg.json')['validation_round'] == 0
    assert artifact(trial / 'rounds/001/context.json')['prompt_round'] == 2
    assert artifact(prior / 'run.json') == init
    sys.path.insert(0, str(Path(__file__).parents[1] / 'eval'))
    from paired_report import compare_batches
    report = compare_batches([repo / 'output/batches/fixture'], repo / 'benchmark')
    assert report['overall']['pairs'] == 1
    row = report['trials'][0]
    assert row['l2_test_timezone'] == row['l3_test_timezone'] == 'UTC'
    assert row['l2_passed'] == row['l3_passed'] == 2 and row['delta_pp'] == 0
    assert row['initial_passed'] == 0 and row['first_prompt_match']
    assert row['l2_requests'] == row['l3_requests'] == 1
    assert row['hit@3'] is None
    with pytest.raises(ValueError, match='Duplicate'):
        compare_batches([repo / 'output/batches/fixture'] * 2, repo / 'benchmark')


def test_reuse_rejects_corruption_wrong_seed_level_and_ambiguous_sources_before_model_load(batch_repo, endpoint):
    import shutil
    repo, env = batch_repo
    prior = setup_prior(batch_repo, endpoint)
    events = Path(env['FIXTURE_EVENTS'])
    before = events.read_text()
    def dry(*flags):
        return execute(repo, env, '--projects', '44', '--models', 'Qwen3-Coder-30B',
                       '--feedback-level', '3', '--dry-run', *flags)
    valid = dry('--initial-from', 'baseline')
    assert valid.returncode == 0 and 'baseline' in valid.stdout
    assert dry('--initial-from', 'baseline', '--seed-base', '43').returncode != 0
    assert dry('--initial-from', 'baseline', '--feedback-level', '2').returncode != 0
    assert dry('--initial-from', '../baseline').returncode != 0
    shutil.copytree(prior.parent, prior.parent.parent / 'duplicate')
    assert dry().returncode != 0
    assert dry('--initial-from', 'fresh').returncode == 0
    (prior / 'rounds/001/src/calculator.py').write_text('changed')
    bad = dry('--initial-from', 'baseline')
    assert bad.returncode != 0 and 'hash' in bad.stderr.lower()
    assert events.read_text() == before
    assert not (repo / 'output/batches/fixture').exists()



def test_reused_initial_regrades_even_without_requests_and_rejects_tampered_evaluation(batch_repo, endpoint):
    import json
    repo, env = batch_repo
    prior = setup_prior(batch_repo, endpoint)
    args = ('--projects', '44', '--models', 'Qwen3-Coder-30B', '--feedback-level', '3',
            '--max-repairs', '0', '--initial-from', 'auto')
    result = execute(repo, env, *args)
    assert result.returncode == 0, result.stderr
    summary = artifact(repo / 'output/batches/fixture/summary.json')[0]
    assert summary['model_request_count'] == 0 and summary['input_tokens'] == 0
    assert summary['initial_recheck_match'] and summary['evaluation_count'] == 1
    assert summary['initial_item_recheck_match']
    assert summary['reused_input_tokens'] > 0 and summary['kg_build_count'] == 0
    path = prior / 'rounds/001/validation.json'
    val = artifact(path)
    val['source_hash'] = 'invalid'
    path.write_text(json.dumps(val))
    bad = execute(repo, env, *args, '--dry-run')
    assert bad.returncode != 0 and 'evaluation' in bad.stderr.lower()
