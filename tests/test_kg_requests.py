import json
from copy import deepcopy
from types import SimpleNamespace
import pytest
from kg.requests import RequestLedger, request_json, infer_links
from kg.schema import ResponseLimitError, EvidenceError, Structure
from kg.sources import index_prd, build_registry


class JsonLLM:
    def __init__(self, responses):
        self.responses = iter(responses)
        self.prompts = []
        self.settings = {'sampling': {'seed': 42, 'temperature': .7}, 'feedback_level': 3}

    def chat(self, prompt):
        self.prompts.append(prompt)
        response = next(self.responses)
        if isinstance(response, BaseException):
            raise response
        return response, {'input_tokens': 10, 'output_tokens': 5, 'reasoning_tokens': 1,
                          'response_complete': True, 'http_attempts': 1, 'retries': 0}


def test_invalid_json_is_bounded(tmp_path):
    llm = JsonLLM(['', 'not json', '<file>wrong</file>', '{}'])
    ledger = RequestLedger(tmp_path)
    def validate(value):
        raise EvidenceError('links must be a list')
    with pytest.raises(ResponseLimitError):
        request_json(llm, purpose='kg_link', prompt='Return links JSON.', validate=validate,
                     ledger=ledger, max_response_retries=3, output_dir=tmp_path / 'stage')
    assert len(llm.prompts) == 4
    assert len(ledger.entries()) == 4
    assert all(r['status'] == 'format_error' for r in ledger.entries())


def test_role_retry_does_not_request_file_blocks(tmp_path):
    llm = JsonLLM(['', '{"ok":true}'])
    request_json(llm, purpose='prd_verify', prompt='Return verification JSON.', validate=lambda x:x,
                 ledger=RequestLedger(tmp_path), max_response_retries=3, output_dir=tmp_path/'stage')
    assert '<file' not in llm.prompts[-1]
    assert 'JSON' in llm.prompts[-1]


def test_model_seed_and_profiles_unchanged(tmp_path):
    llm = JsonLLM(['{}','{}','{}'])
    settings = deepcopy(llm.settings)
    ledger = RequestLedger(tmp_path)
    for role in ('kg_link','prd_edit','prd_verify'):
        request_json(llm, purpose=role, prompt='JSON', validate=lambda x:x, ledger=ledger,
                     max_response_retries=0, output_dir=tmp_path/role)
    assert llm.settings == settings
    assert [r['purpose'] for r in ledger.entries()] == ['kg_link','prd_edit','prd_verify']


def test_links_are_anchored_and_outcome_blind(tmp_path):
    p=tmp_path/'selected.md'; p.write_text('Calculate fare.')
    doc=index_prd(p.read_text(),revision_id=0)
    reg=build_registry(p,'API',None)
    s=Structure({'fare.pay': {'id':'fare.pay','kind':'function','module':'fare','text':'return 3'}},
                [], {'SECRET_TEST':{'status':'fail'}}, [], 'code')
    llm=JsonLLM(['{"links":[]}', '{"conflicts":[]}'])
    assert infer_links(llm,document=doc,structure=s,domain_model='',registry=reg,
                       ledger=RequestLedger(tmp_path),max_response_retries=0,output_dir=tmp_path/'links') == []
    assert 'SECRET_TEST' not in llm.prompts[0]
    assert 'consistent_defect' not in llm.prompts[0]


def test_chunks_cover_all_anchors_or_fail_explicitly(tmp_path):
    from context import ContextBudgetError
    llm=JsonLLM([])
    llm.runtime=SimpleNamespace(preflight=lambda p:{'tokens':100000,'runtime':{'context_length':32768}})
    p=tmp_path/'selected.md';p.write_text('A rule.')
    with pytest.raises(ContextBudgetError):
        infer_links(llm,document=index_prd('A rule.',revision_id=0),
                     structure=Structure({},[],{},[],'code'),domain_model='',registry=build_registry(p,'API',None),
                     ledger=RequestLedger(tmp_path),max_response_retries=0,output_dir=tmp_path/'links')
    assert not llm.prompts


def test_request_ledger_keeps_missing_usage(tmp_path):
    error=RuntimeError('connection failed')
    llm=JsonLLM([error])
    ledger=RequestLedger(tmp_path)
    with pytest.raises(RuntimeError,match='connection failed'):
        request_json(llm,purpose='kg_link',prompt='JSON',validate=lambda x:x,ledger=ledger,
                     max_response_retries=3,output_dir=tmp_path/'links')
    assert len(ledger.entries()) == 1
    assert ledger.entries()[0]['usage'] is None
    assert ledger.entries()[0]['status'] == 'api_error'
