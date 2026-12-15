import json
from pathlib import Path
import pytest
from test_batch import batch_repo, execute, CODE, DOMAIN
from conftest import completion
from test_repair import BAD
from kg.schema import POLICY


def test_l3_batch_forwards_policy_and_top_k(batch_repo,endpoint):
    repo,env=batch_repo
    with endpoint([(200,completion(CODE)),(200,completion(DOMAIN)),(200,completion(CODE))]) as (url,requests):
        env['LMSTUDIO_API_BASE']=url
        result=execute(repo,env,'--models','Qwen3-Coder-30B','--projects','44','--pipeline','both',
                       '--feedback-level','3','--kg-top-k','2')
    assert result.returncode==0,result.stdout+result.stderr
    batch=repo/'output/batches/fixture'
    manifest=json.loads((batch/'manifest.json').read_text())
    assert manifest['feedback_policy']==POLICY and manifest['kg_top_k']==2
    rows=json.loads((batch/'summary.json').read_text())
    assert len(rows)==2 and all(r['status']=='passed' and r['feedback_level']==3
                               and r['feedback_policy']==POLICY for r in rows)
    assert '--kg-top-k 2' in (batch/'run.log').read_text()
    reports=json.loads((batch/'analysis/metrics.json').read_text())
    assert len(reports)==2 and all(r['final']['commands_passed']==1 for r in reports)
    assert (batch/'analysis/revisions.csv').is_file()
    assert (batch/'run.log').read_text().rindex('UNLOAD') < (batch/'run.log').read_text().index('POSTHOC KG')
    assert len(requests)==3


@pytest.mark.parametrize('args',[('--feedback-level','1','--kg-top-k','3'),
    ('--feedback-level','3','--kg-top-k','0'),('--feedback-level','3','--kg-top-k','11')])
def test_invalid_kg_options_rejected_before_load(batch_repo,args):
    repo,env=batch_repo
    result=execute(repo,env,*args)
    assert result.returncode!=0
    assert not (repo/'output').exists() and not Path(env['FIXTURE_EVENTS']).exists()


def test_each_trial_reloads_and_has_empty_history(batch_repo,endpoint):
    repo,env=batch_repo
    with endpoint([(200,completion(CODE))]) as (url,requests):
        env['LMSTUDIO_API_BASE']=url
        result=execute(repo,env,'--models','gpt-oss-20b','--projects','37','--feedback-level','3','--iters','2')
    assert result.returncode==0,result.stdout+result.stderr
    assert [r['seed'] for r in requests]==[42,43]
    assert len({r['model'] for r in requests})==2
    assert all('<RepairHistory>\n[]\n</RepairHistory>' in r['messages'][-1]['content'] for r in requests)
    assert Path(env['FIXTURE_EVENTS']).read_text().count('load ')==4  # load + unload per trial


def test_normal_grounding_stop_advances_and_api_error_stops(batch_repo,endpoint):
    repo,env=batch_repo
    with endpoint([(200,completion(BAD)),(200,completion('{"links":[]}')),
                   (200,completion(CODE))]) as (url,requests):
        env['LMSTUDIO_API_BASE']=url
        result=execute(repo,env,'--models','Qwen3-Coder-30B','--projects','37','44','--feedback-level','3')
    assert result.returncode==0,result.stdout+result.stderr
    rows=json.loads((repo/'output/batches/fixture/summary.json').read_text())
    assert {r['status'] for r in rows}=={'no_supported_prd_repair','passed'}


def test_dry_run_never_calls_models(batch_repo):
    repo,env=batch_repo
    result=execute(repo,env,'--feedback-level','3','--dry-run')
    assert result.returncode==0,result.stdout+result.stderr
    assert json.loads(result.stdout)['kg_top_k']==3
    assert not (repo/'output').exists() and not Path(env['FIXTURE_EVENTS']).exists()


def test_api_error_stops_remaining_kg_trials(batch_repo,endpoint):
    repo,env=batch_repo
    error={'error':{'message':'fixture invalid request','type':'invalid_request_error'}}
    with endpoint([(400,error)]) as (url,requests):
        env['LMSTUDIO_API_BASE']=url
        result=execute(repo,env,'--models','Qwen3-Coder-30B','--projects','37','44','--feedback-level','3')
    assert result.returncode!=0
    assert len(requests)==1
    rows=json.loads((repo/'output/batches/fixture/summary.json').read_text())
    assert len(rows)==1 and rows[0]['status']=='api_error'
    assert not list((repo/'output/Qwen3-Coder-30B/fixture').glob('44-*'))
