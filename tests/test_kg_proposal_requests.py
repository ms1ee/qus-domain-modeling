import json
import pytest

from kg import requests
from test_kg_requests import JsonLLM
from test_kg_link_protocol import inputs, implementation


def test_retry_can_replace_the_initial_output_contract(tmp_path):
    llm=JsonLLM(['invalid json','{"ok":true}'])
    value=requests.request_json(llm,purpose='kg_link',prompt='INITIAL_CONTRACT',
        validate=lambda x:x,ledger=requests.RequestLedger(tmp_path/'ledger'),
        max_response_retries=1,output_dir=tmp_path/'json',
        repair_prompt=lambda details:'CORRECT_JSON_ONLY\n'+json.dumps(details))
    assert value=={'ok':True}
    assert llm.prompts[0]=='INITIAL_CONTRACT'
    assert llm.prompts[1].startswith('CORRECT_JSON_ONLY\n')
    assert 'INITIAL_CONTRACT' not in llm.prompts[1]


def test_proposal_only_phase_uses_a_separate_correction_contract_and_keeps_anchors(tmp_path):
    data=inputs(tmp_path)
    llm=JsonLLM([json.dumps({'links':[implementation(),implementation('R0002',symbol_id='missing.member')]}),
                json.dumps({'repairs':[{'index':1,'entry':implementation('R0002')} ]})])
    ledger=requests.RequestLedger(tmp_path/'ledger')
    links=requests.propose_links(llm,**data,ledger=ledger,max_response_retries=1,output_dir=tmp_path/'proposals')
    assert [x['requirement_id'] for x in links]==['R0001','R0002']
    assert links[1]['source_anchors']['code']['quote']==data['structure'].symbols['fare.pay']['text']
    assert len(ledger.entries())==2
    material=json.loads(llm.prompts[1].split('\nInput JSON:\n')[1])
    assert material['correction']['accepted_indices']==[0]
    assert material['valid_symbol_ids']==['fare.pay']
    assert 'TEST_ONLY_SECRET' not in llm.prompts[1]
    assert not llm.prompts[1].startswith(requests.LINK_RULES)
    assert json.loads((tmp_path/'proposals/status.json').read_text())['status']=='complete'
    with pytest.raises(FileExistsError):
        requests.propose_links(llm,**data,ledger=ledger,max_response_retries=1,output_dir=tmp_path/'proposals')
