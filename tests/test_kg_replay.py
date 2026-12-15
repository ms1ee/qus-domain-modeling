import json
from pathlib import Path

import pytest
import generate
from artifacts import ArtifactIntegrityError, snapshot_hashes
from test_kg_controller import trial, responses
from test_repair import FakeLLM


@pytest.fixture
def archive(tmp_path,tiny_benchmark):
    prd=(tiny_benchmark/'44/vanilla_PRD.md').read_text()
    replies=responses(prd)
    _,root,state=trial(tmp_path,tiny_benchmark,replies[:3]+['{"status":"no_supported_edit"}'],
                       name='archive',max_response_retries=0)
    assert state['status']=='no_supported_prd_repair'
    return root,replies[3:]


def replay(root,dest,llm,**kwargs):
    from kg.replay import load_diagnosis, replay_edit
    source=load_diagnosis(root, benchmark=Path(generate.BENCHMARK_DIR)/'44',
        interface=generate.BENCHMARKS['44']['interface'],
        scored_items=dict(generate.evaluation.unit_test_items('44')))
    return replay_edit(source,dest,llm,code_generator=generate.run_code_trial,**kwargs)


def test_saved_graph_replay_is_isolated_and_charges_only_new_calls(tmp_path,archive):
    root,replies=archive
    original=snapshot_hashes(root)
    llm=FakeLLM(replies)
    dest=tmp_path/'check'
    result=replay(root,dest,llm)
    assert result['status']=='passed'
    assert result['mode']=='kg_edit_replay'
    assert result['initial_passed']==0 and result['candidate_passed']==1
    assert result['final_passed']==1 and result['total']==1
    assert result['usage']['model_request_count']==3
    assert result['usage']['kg_request_count']==0
    assert result['usage']['evaluation_count']==result['usage']['code_change_count']==1
    assert result['usage']['prd_revision_count']==1
    assert len(llm.prompts)==3 and 'return 0' not in llm.prompts[-1]
    assert (dest/'revisions/001/generation/result.json').is_file()
    assert (dest/'repair_attempts/000/prd.diff').is_file()
    assert not (dest/'run.json').exists()
    assert snapshot_hashes(root)==original
    with pytest.raises(FileExistsError):
        replay(root,dest,FakeLLM([]))


@pytest.mark.parametrize('file',['result.json','revisions/000/generation/src/calculator.py',
    'revisions/000/kg/feedback.json','revisions/000/kg/ranking.json',
    'revisions/000/kg/link-requests/links.json','revisions/000/kg/graph.json',
    'revisions/000/kg/link-requests/status.json','revisions/000/kg/runtime.json','inputs.json'])
def test_modified_input_fails_before_request(tmp_path,archive,file):
    root,_=archive
    path=root/file
    path.write_text('[]' if 'links.json' in file else '{}')
    llm=FakeLLM([])
    with pytest.raises(ArtifactIntegrityError):
        replay(root,tmp_path/'check',llm)
    assert not llm.prompts


def test_budget_check_and_no_supported_edit_never_sample_code(tmp_path,archive):
    root,_=archive
    llm=FakeLLM(['{"status":"no_supported_edit"}'])
    result=replay(root,tmp_path/'measure',llm,measure_only=True)
    assert result['status']=='measured' and not llm.prompts
    result=replay(root,tmp_path/'abstained',llm)
    assert result['status']=='no_supported_prd_repair'
    assert result['initial_passed']==result['final_passed']==0 and result['candidate_passed'] is None
    assert result['usage']['model_request_count']==1 and result['usage']['code_request_count']==0
    assert result['usage']['evaluation_count']==result['usage']['prd_revision_count']==0


def test_replay_respects_profile_and_rejects_writing_into_source(tmp_path,archive):
    root,replies=archive
    llm=FakeLLM(replies)
    with pytest.raises(ValueError):
        replay(root,root/'inside',llm)
    assert not (root/'inside').exists()
    llm.settings={'sampling':{'seed':90}}
    with pytest.raises(ValueError,match='settings'):
        replay(root,tmp_path/'check',llm)
    assert not llm.prompts


def test_cli_validates_before_loading_and_never_leaves_owned_model(tmp_path,archive,monkeypatch):
    import replay_kg
    from contextlib import nullcontext
    from types import SimpleNamespace
    events=[]
    root,_=archive
    monkeypatch.setattr(replay_kg,'experiment_lock',nullcontext)
    monkeypatch.setattr(replay_kg,'LOCAL_MODELS',['fixture'])
    monkeypatch.setattr(replay_kg,'load_profile',lambda key:{'identifier_env':'TEST_REPLAY_ID'})
    monkeypatch.setattr(replay_kg,'MODELS',{'fixture':('lmstudio','test')})
    monkeypatch.setattr(replay_kg,'connection',lambda profile:('local','test'))
    monkeypatch.setattr(replay_kg,'Runtime',lambda *args:SimpleNamespace(
        prepare=lambda exclusive:events.append(('load',exclusive)) or {'instance_reference':'mine'},
        unload=lambda ref:events.append(('unload',ref))))
    llm=FakeLLM([RuntimeError('endpoint offline')])
    llm.set_trial_options=lambda **kw:None
    monkeypatch.setattr(replay_kg,'make_llm',lambda name:llm)
    dest=tmp_path/'check'
    with pytest.raises(RuntimeError,match='endpoint offline'):
        replay_kg.main([str(root),str(dest)])
    assert events==[('load',True),('unload','mine')]
    assert json.loads((dest/'replay.json').read_text())['status']=='error'
    (root/'revisions/000/kg/ranking.json').write_text('{}')
    with pytest.raises(ArtifactIntegrityError):
        replay_kg.main([str(root),str(tmp_path/'second')])
    assert len(events)==2
