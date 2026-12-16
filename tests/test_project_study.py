"""Matched trials using the real entrypoint and evaluator with a local model double."""
import json
from pathlib import Path
import subprocess
import sys

import pytest

from conftest import completion
from test_batch import batch_repo, execute, DOMAIN
from test_provenance import benchmark, artifact
from test_repair import BAD, GOOD

sys.path.insert(0, str(Path(__file__).parents[1] / 'eval'))
from study_report import transitions, candidate_changes, summarize, COUNTS


def test_full_study_dry_run_has_fixed_dimensions_and_no_writes():
    repo = Path(__file__).parents[1]
    p = subprocess.run([sys.executable, str(repo/'generate/run_batch.py'), '--study', '--dry-run'],
                       capture_output=True, text=True, check=True)
    plan = json.loads(p.stdout)
    assert (plan['trials'], plan['initials'], plan['max_charged_repairs']) == (192, 48, 720)
    assert len(plan['stages']) == len({s['run_name'] for s in plan['stages']}) == 16
    for i, stage in enumerate(plan['stages']):
        assert stage['seeds'] == [42] and stage['iters'] == 1 and stage['max_response_retries'] == 3
        assert stage['feedback_level'] == i % 4 and stage['max_repairs'] == (5 if i % 4 else 0)
        if i % 4:
            assert stage['shared_initial'] == plan['stages'][i-i%4]['run_name']
        else:
            assert stage['neutral_initial']
        assert not (repo/'output/batches'/stage['run_name']).exists()
    assert not (repo/'output/studies'/plan['study']).exists()


def run(batch_repo, endpoint, texts, *args):
    repo, env = batch_repo
    with (repo/'generate/config.py').open('a') as config:
        config.write('\nBENCHMARKS["44"]["interface"] = "calculator\\n  add(a,b)"\n')
    with endpoint([(200, completion(v) if isinstance(v, str) else v) for v in texts]) as (url, requests):
        env['LMSTUDIO_API_BASE'] = url
        p = execute(repo, env, '--study', '--models', 'Qwen3-Coder-30B', '--projects', '44',
                    '--pipeline', 'direct', *args, cli_defaults=True)
    assert p.returncode == 0, p.stdout[-1800:] + p.stderr
    directory = repo/'output/studies/fixture'
    assert artifact(directory/'status.json')['status'] == 'completed'
    return [r['messages'][-1]['content'] for r in requests], artifact(directory/'report.json')


def test_matched_generation_rechecks_feedback_costs_and_offline_labels(batch_repo, endpoint):
    repo, env = batch_repo
    benchmark(repo/'benchmark', variant='complete_defect')
    labels = repo/'benchmark/44/complete_defect_log.json'
    labels.write_text(json.dumps({'edits': [
        dict(section='2.1', modified='- Add integers', target_metrics=['6.1'], original='SECRET_LABEL'),
        dict(section='2.1', modified='', target_metrics=['6.2'], original='DELETED_SECRET')]}))
    prompts, report = run(batch_repo, endpoint, [DOMAIN, 'invalid', BAD, GOOD, GOOD, GOOD],
                          '--pipeline', 'modeling', '--prd', 'complete_defect')
    assert len(prompts) == 6
    assert all('SECRET' not in p and 'test_hidden' not in p for p in prompts)
    for text in prompts[1:3]:
        assert 'repair limit' not in text and 'feedback_enabled' not in text and 'budget' not in text
        assert '<LatestValidation>' not in text and '<DomainModel>' in text
    for p in prompts[-3:]:
        assert 'return 0' in p and 'return a+b' not in p and 'format_error' in p and '<DomainModel>' in p
    assert '"6.1"' not in prompts[3] and '"6.1"' in prompts[4] and '"6.1"' in prompts[5]
    assert all('<Provenance>' not in p for p in prompts[:-1]) and '<Provenance>' in prompts[-1]
    assert report['comparison'][0]['first_repair_context_match']
    rows = report['trials']
    assert [r['final_passed'] for r in rows] == [0, 2, 2, 2]
    assert len({r['common_source'] for r in rows}) == 1
    assert [r['actual_model_request_count'] for r in rows] == [3, 1, 1, 1]
    assert [r['actual_input_tokens'] for r in rows] == [300, 100, 100, 100]
    assert [r['equivalent_input_tokens'] for r in rows] == [300, 400, 400, 400]
    assert rows[3]['recheck_seconds'] > 0 and rows[3]['equivalent_evaluation_count'] == 2
    assert rows[3]['deleted_only_passed'] == rows[3]['retained_passed'] == 1
    assert rows[3]['target_repair_rate'] == 1 and rows[3]['functional_repair_rate'] == 1
    assert rows[3]['non_target_regression_rate'] is None
    assert len(report['items']) == 8
    assert report['paired']['scored_pairs'] == 1 and report['paired']['equal'] == 1
    assert Path(env['FIXTURE_EVENTS']).read_text().count('unload ') == 4
    study = repo/'output/studies/fixture'
    cmd = [sys.executable, str(repo/'eval/study_report.py'), str(study)]
    assert subprocess.run(cmd, env=env).returncode == 0
    assert artifact(study/'report.json') == report
    trial = repo/'output/Qwen3-Coder-30B/fixture_p0_l0/44-complete_defect-modeling-iter-0'
    (trial/'rounds/001/src/calculator.py').write_text('changed')
    assert subprocess.run(cmd, env=env, capture_output=True).returncode != 0


@pytest.mark.parametrize('response, calls, status', [
    ('invalid', 4, 'response_retry_limit'), (completion('partial', 'length'), 1, 'repair_limit')])
def test_unscored_is_propagated_without_more_inference(batch_repo, endpoint, response, calls, status):
    prompts, report = run(batch_repo, endpoint, [response], '--prd', 'vanilla')
    assert len(prompts) == calls and len(report['trials']) == 4
    assert [r['status'] for r in report['trials']] == [status] + ['unscored_initial']*3
    assert all(r['final_passed'] is None for r in report['trials'])
    assert all(r['unscored'] == 1 and r['mean_pass_rate'] is None for r in report['summary'])
    assert all(r['unscored_rate'] == 1 and r['mean_pass_rate_zero_filled'] == 0 for r in report['summary'])
    assert not report['items'] and report['comparison'][0]['l3_minus_l2_pp'] is None


def test_summary_keeps_true_zero_and_missing_separate():
    row = dict.fromkeys(COUNTS, 0)
    result = summarize([dict(row, feedback_level=0, pass_rate=rate) for rate in [0, 0.6, None]])
    assert result['scored'] == 2 and result['mean_pass_rate'] == pytest.approx(0.3)
    assert result['unscored_rate'] == pytest.approx(1/3)
    assert result['mean_pass_rate_zero_filled'] == pytest.approx(0.2)


def test_transitions_blockage_ties_and_non_target_regressions():
    def item(status, msg=''):
        return dict(status=status, cases=[dict(status=status, message=msg)])
    blocked, bad, ok = item('error', 'ImportError'), item('fail', 'AssertionError'), item('pass')
    rows = transitions({'a': blocked, 'b': bad, 'c': ok, 'd': blocked},
                       {'a': bad, 'b': ok, 'c': bad, 'd': item('timeout')},
                       {'b': {1}}, {'b', 'a'}, False)
    assert rows[0]['unblocked'] and not rows[0]['blocked_passed']
    assert rows[1]['functional_repaired'] and rows[1]['target_type'] == 'mixed'
    assert rows[2]['non_target_regressed'] and not rows[3]['unblocked']
    assert not any(r['non_target_passes'] for r in transitions({'c': ok}, {'c': bad}, {}, set(), True))
    records = [dict(evaluation_executed=True, budget_round=1, rollback_to_round=None,
                    item_changes={'regressed': ['c'], 'improved': ['b']})]
    assert candidate_changes(records)['equal_score_regressions'] == 1


def test_recheck_rejects_equal_score_with_changed_items(tiny_benchmark, tmp_path, monkeypatch):
    import generate
    import initial
    from test_repair import FakeLLM, code
    benchmark(tiny_benchmark)
    monkeypatch.setitem(generate.BENCHMARKS['44'], 'interface', 'calculator\n  add(a,b)')
    prd = (tiny_benchmark/'44/vanilla_PRD.md').read_text()
    base = tmp_path/'source'/'trial'
    original = generate.run_once(FakeLLM([code('4')]), '44', prd, False, base,
                                 feedback_level=0, neutral_initial=True)
    assert original['initial_passed'] == 1
    pair = initial._validate(base, original, tiny_benchmark/'44')
    pair.outcomes = {k: not v for k, v in pair.outcomes.items()}
    llm = FakeLLM([GOOD])
    result = generate.run_once(llm, '44', prd, False, tmp_path/'arm', feedback_level=2, paired=pair)
    assert result['status'] == 'integrity_error' and not llm.prompts
    assert result['initial_recheck_match'] and not result['initial_item_recheck_match']
    assert result['initial_recheck_differences'] == ['6.1', '6.2']
    assert (tmp_path/'arm/rounds/000/recheck-mismatch.json').is_file()
    assert not (tmp_path/'arm/result.json').exists()
