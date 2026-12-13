"""Contracts for candidate coverage, isolated judgments and fail-closed diagnostics."""
import json
from types import SimpleNamespace

import pytest

from test_kg_structured_assessment import mapping_row, conflict_row
from test_kg_claim_coverage import bundle
from kg import requests
from kg.graph import build_graph
from kg.ranking import diagnose
from kg.schema import Structure
from kg.sources import build_registry, index_prd


class PairLLM:
    def __init__(self, *, malformed=None, conflict='uncertain'):
        self.prompts = []
        self.malformed = malformed
        self.conflict = conflict
        self.settings = {'sampling': {'seed': 42}}

    def chat(self, prompt):
        self.prompts.append(prompt)
        if prompt.startswith(requests.LINK_RULES):
            result = {'links': [{'kind': 'implements', 'requirement_id': 'R0001',
                                'symbol_id': 'fare.pay', 'concept': 'ticket fare'}]}
        elif '\nInput JSON:\n' in prompt:
            data = json.loads(prompt.split('\nInput JSON:\n', 1)[1].split('\nThe previous response')[0])
            c = data['candidate']
            if self.malformed == c['candidate_id'][0]:
                result = {'assessments': []}
            else:
                result = {'assessments': [mapping_row(c['candidate_id']) if 'symbol' in data else
                    conflict_row(c['candidate_id'], overlap='uncertain' if self.conflict == 'uncertain' else 'yes',
                                 compatible='yes' if self.conflict == 'not_conflict' else 'no')]}
        else:
            result = {'conflicts': []}  # Characterizes the previous open-search behavior.
        return json.dumps(result), {'input_tokens': 10, 'output_tokens': 5,
                                  'response_complete': True, 'reasoning_tokens': 0}


def run_pair_pipeline(tmp_path, llm):
    selected = tmp_path / 'selected.md'
    selected.write_text('- Base ticket fare is 3 credits.\n- Base ticket fare is 4 credits.\n')
    doc = index_prd(selected.read_text(), revision_id=0)
    structure = Structure({'fare.pay': {'id': 'fare.pay', 'kind': 'function',
        'module': 'fare', 'text': 'def pay():\n    return 3 # CODE_SECRET',
        'path': 'fare.py', 'start_line': 1, 'end_line': 2, 'sha256': 'file'}}, [], {
        'TEST_SECRET': {'resolved': True, 'targets': ['fare.pay'],
                        'test_ids': ['test:fare'], 'reasons': []}}, [], 'code-hash')
    ledger = requests.RequestLedger(tmp_path / 'ledger')
    links = requests.infer_links(llm, document=doc, structure=structure, domain_model='DOMAIN_SECRET',
        registry=build_registry(selected, 'INTERFACE_SECRET', None), ledger=ledger,
        max_response_retries=0, output_dir=tmp_path / 'links')
    return doc, structure, links, ledger


def test_neighbor_is_reviewed_even_when_conflict_verdict_is_uncertain(tmp_path):
    llm = PairLLM()
    doc, structure, links, ledger = run_pair_pipeline(tmp_path, llm)
    assert {x['requirement_id'] for x in links if x['kind'] == 'implements'} == {'R0001', 'R0002'}
    assert not any(x['kind'] == 'conflict' for x in links)
    # The newly proposed counterpart really reaches the existing test/function graph.
    graph = build_graph(doc, structure, '', links)
    validation = {'source_hash': structure.source_hash, 'items': {
        'TEST_SECRET': {'status': 'fail', 'cases': [{'status': 'fail', 'message': 'AssertionError'}]}}}
    diag = diagnose(graph, validation, top_k=1)
    assert {p['requirement_id'] for p in diag.paths} == {'R0001', 'R0002'}
    candidate_file = json.loads((tmp_path / 'links/pair-review/mapping-candidates.json').read_text())
    assert candidate_file['unreviewed_requirements'] == []
    assert len(candidate_file['candidates']) == 2


def test_conflict_calls_contain_exactly_one_pair_and_no_other_authority(tmp_path):
    llm = PairLLM(conflict='conflict')
    _, _, links, ledger = run_pair_pipeline(tmp_path, llm)
    calls = [p for p in llm.prompts if p.startswith((requests.CONFLICT_RULES, requests.SCALAR_CONFLICT_RULES))]
    assert len(calls) == 1
    payload = json.loads(calls[0].split('\nInput JSON:\n')[1])
    assert len(payload['requirements']) == 2
    assert payload['candidate']['requirement_id'] == 'R0001'
    assert payload['candidate']['other_requirement_id'] == 'R0002'
    for secret in ('CODE_SECRET', 'TEST_SECRET', 'DOMAIN_SECRET', 'INTERFACE_SECRET'):
        assert secret not in calls[0]
    assert sum(x['kind'] == 'conflict' for x in links) == 1
    assert [e['purpose'] for e in ledger.entries()].count('kg_conflict') == 1


@pytest.mark.parametrize('kind,stage,n', [('C', 'conflict', 1), ('M', 'mapping', 2)])
def test_missing_pair_verdict_is_not_a_negative_judgment(tmp_path, kind, stage, n):
    _, _, links, ledger = run_pair_pipeline(tmp_path, PairLLM(malformed=kind))
    status = json.loads((tmp_path / 'links/status.json').read_text())
    assert status['status'] == 'partial' and 'failed_stage' not in status
    assert status[stage]['total'] == status[stage]['unresolved'] == n
    assert status[stage]['coverage'] == status[stage]['uncertain'] == 0
    assert status[stage]['unresolved_rate'] == 1
    assert len(status['unresolved_candidates']) == n
    assert len(ledger.entries()) == 4
    assert len(links) == (2 if kind == 'C' else 0)
    assert all(link['kind'] == 'implements' for link in links)
    if kind == 'M':
        assert status['conflict']['uncertain'] == status['conflict']['reviewed'] == 1


def test_next_mapping_is_reviewed_after_exhaustion(tmp_path):
    llm = PairLLM()
    original = llm.chat
    def one_missing(prompt):
        text, usage = original(prompt)
        return ('bad' if '"candidate_id": "M0001"' in prompt else text), usage
    llm.chat = one_missing
    _, _, links, _ = run_pair_pipeline(tmp_path, llm)
    assert [link['requirement_id'] for link in links] == ['R0002']
    path = tmp_path/'links/pair-review'
    progress = json.loads((path/'progress.json').read_text())
    assert progress['coverage'] == progress['unresolved_rate'] == 0.5
    assert progress['processed'] == 2
    rows = json.loads((path/'assessments.json').read_text())
    assert [row['verdict'] for row in rows] == ['unresolved','related']
    assert rows[0]['last_request_id'] == '00002-kg_link'
    assert rows[0]['candidate_id'] == 'M0001'


def test_api_failure_during_pair_review_remains_fatal(tmp_path):
    llm = PairLLM()
    original = llm.chat
    def offline(prompt):
        if prompt.startswith(requests.MAPPING_RULES):
            raise RuntimeError('server disconnected')
        return original(prompt)
    llm.chat = offline
    with pytest.raises(RuntimeError, match='server disconnected'):
        run_pair_pipeline(tmp_path, llm)
    assert not (tmp_path/'links/links.json').exists()
    status = json.loads((tmp_path / 'links/status.json').read_text())
    assert status['status'] == 'incomplete' and status['failed_stage'] == 'kg_link'


def test_outside_candidate_and_duplicate_verdicts_are_rejected(tmp_path):
    llm = PairLLM()
    original = llm.chat
    def bad_response(prompt):
        text, usage = original(prompt)
        if prompt.startswith((requests.CONFLICT_RULES, requests.SCALAR_CONFLICT_RULES)):
            value = json.loads(text)
            value['assessments'] = [{'candidate_id': 'C9999', 'verdict': 'conflict', 'reason': 'Foreign ID'}]
            return json.dumps(value), usage
        return text, usage
    llm.chat = bad_response
    _, _, links, _ = run_pair_pipeline(tmp_path, llm)
    assert not any(link['kind'] == 'conflict' for link in links)
    assert json.loads((tmp_path/'links/status.json').read_text())['unresolved_candidates'][0]['candidate_id'] == 'C0001'


def test_over_budget_pair_does_not_silently_drop_material(tmp_path):
    from context import ContextBudgetError
    llm = PairLLM()
    llm.runtime = SimpleNamespace(preflight=lambda p: {
        'tokens': 100000 if '\nInput JSON:\n' in p else 100,
        'runtime': {'context_length': 32768}})
    with pytest.raises(ContextBudgetError):
        run_pair_pipeline(tmp_path, llm)
    assert len(llm.prompts) == 1
    assert not (tmp_path / 'links/links.json').exists()
