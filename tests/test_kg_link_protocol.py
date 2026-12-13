import json
from types import SimpleNamespace

import pytest

from test_kg_structured_assessment import mapping_row, conflict_row
from kg.graph import build_graph
from kg.requests import RequestLedger, infer_links, MAPPING_RULES
from kg.schema import ResponseLimitError, Structure
from kg.sources import build_registry, index_prd
from test_kg_requests import JsonLLM


def inputs(tmp_path):
    text = '- **Fare**: Keep  two spaces.\n- Return the total.\n- Apply on weekends.\n'
    p = tmp_path / 'selected.md'
    p.write_text(text)
    document = index_prd(text, revision_id=0)
    structure = Structure({'fare.pay': {
        'id': 'fare.pay', 'kind': 'function', 'module': 'fare', 'path': 'fare.py',
        'start_line': 2, 'end_line': 3, 'sha256': 'file-hash',
        'text': 'def pay(x):\n    return x  # CODE_ONLY_SECRET\n',
    }}, [], {'TEST_ONLY_SECRET': {'test_ids': [], 'targets': [], 'test_targets': {},
                                'resolved': False, 'reasons': ['fixture']}}, [], 'code-hash')
    return dict(document=document, structure=structure, domain_model='',
                registry=build_registry(p, 'Fixed interface.', None))


def implementation(rid='R0001', **extra):
    return {'kind': 'implements', 'requirement_id': rid, 'symbol_id': 'fare.pay',
            'concept': 'fare rule', **extra}


def run_links(tmp_path, replies, retries=0, **overrides):
    data = inputs(tmp_path)
    data.update(overrides)
    class ProposalFixtureLLM(JsonLLM):
        # Pair judgments are a separate external-model boundary. These tests
        # exercise the proposal ID/anchor/partial-correction contract.
        def chat(self, prompt):
            if prompt.startswith(MAPPING_RULES):
                self.prompts.append(prompt)
                payload = json.loads(prompt.split('\nInput JSON:\n')[1])
                return json.dumps({'assessments': [mapping_row(payload['candidate']['candidate_id'])]}), {
                    'input_tokens': 10, 'output_tokens': 5, 'response_complete': True}
            return super().chat(prompt)
    llm = ProposalFixtureLLM([json.dumps(x) if not isinstance(x, str) else x
                             for x in replies if x != {'conflicts': []}])
    ledger = RequestLedger(tmp_path / 'trial')
    result = infer_links(llm, **data, ledger=ledger, max_response_retries=retries,
                         output_dir=tmp_path / 'links')
    return result, llm, ledger, data


def test_ids_attach_exact_markdown_spaces_and_code_coordinates(tmp_path):
    links, llm, ledger, data = run_links(tmp_path, [
        {'links': [implementation()]}, {'conflicts': []}])
    link = links[0]
    assert link['prd_quote'] == '- **Fare**: Keep  two spaces.'
    assert link['code_quote'] == 'def pay(x):\n    return x  # CODE_ONLY_SECRET\n'
    assert link['source_anchors']['requirement']['start'] == 0
    assert link['source_anchors']['requirement']['end'] == 29
    assert link['source_anchors']['code']['start_line'] == 2
    assert link['source_anchors']['code']['file_sha256'] == 'file-hash'
    graph = build_graph(data['document'], data['structure'], '', links)
    assert all(e['method'] == 'llm_inferred' for _, _, e in graph.graph.edges(data=True))


def test_optional_domain_id_attaches_supplied_span_without_retyping(tmp_path):
    links, llm, _, data = run_links(tmp_path, [
        {'links': [implementation(domain_id='D0001')]}, {'conflicts': []}],
        domain_model='**FareCalculator**  keeps spaces.\nOther element.\n')
    assert links[0]['domain_quote'] == '**FareCalculator**  keeps spaces.'
    assert links[0]['source_anchors']['domain']['start'] == 0
    graph = build_graph(data['document'], data['structure'], data['domain_model'], links)
    assert any(e['relation'] == 'modeled_by' for _, _, e in graph.graph.edges(data=True))


def test_only_invalid_entry_is_corrected_and_valid_entry_is_retained(tmp_path):
    links, llm, ledger, _ = run_links(tmp_path, [
        {'links': [implementation(), implementation('R9999')]},
        {'repairs': [{'index': 1, 'entry': implementation('R0002')}]},
        {'conflicts': []},
    ], retries=1)
    assert [x['requirement_id'] for x in links] == ['R0001', 'R0002']
    retry = json.loads((tmp_path / 'links/chunk-000/rejection-0.json').read_text())
    assert retry['accepted_indices'] == [0]
    assert retry['issues'][0]['index'] == 1
    assert retry['issues'][0]['field'] == 'requirement_id'
    assert retry['issues'][0]['entry']['requirement_id'] == 'R9999'
    assert 'R9999' in llm.prompts[1] and 'repairs' in llm.prompts[1]
    assert len(ledger.entries()) == 4  # Two proposal requests and two pair reviews.
    assert json.loads((tmp_path / 'links/status.json').read_text())['status'] == 'complete'


@pytest.mark.parametrize('correction', [
    {'repairs': []},
    {'repairs': [{'index': 0, 'entry': implementation('R0002')}]},
    {'repairs': [{'index': 1, 'entry': implementation('R0002')},
                 {'index': 1, 'entry': implementation('R0003')}]},
    {'links': []},
])
def test_bad_corrections_cannot_clear_pending_or_replace_accepted(tmp_path, correction):
    with pytest.raises(ResponseLimitError) as error:
        run_links(tmp_path, [{'links': [implementation(), implementation('R9999')]}, correction], retries=1)
    assert error.value.stage == 'kg_link'
    state = json.loads((tmp_path / 'links/chunk-000/selection.json').read_text())
    assert state['status'] == 'incomplete'
    assert state['accepted']['0']['requirement_id'] == 'R0001'
    assert list(state['pending']) == ['1']
    assert json.loads((tmp_path / 'links/status.json').read_text())['status'] == 'incomplete'
    assert not (tmp_path / 'links/links.json').exists()


@pytest.mark.parametrize('entry,field', [
    (implementation(symbol_id='outside.symbol'), 'symbol_id'),
    (implementation(domain_id='D9999'), 'domain_id'),
    (implementation(prd_quote='invented authority'), 'fields'),
])
def test_foreign_ids_and_model_supplied_quotes_are_rejected(tmp_path, entry, field):
    with pytest.raises(ResponseLimitError):
        run_links(tmp_path, [{'links': [entry]}])
    rejection = json.loads((tmp_path / 'links/chunk-000/rejection-0.json').read_text())
    assert rejection['issues'][0]['field'] == field


def test_conflict_stage_is_separate_and_blind_to_code_tests_and_domain(tmp_path):
    from kg.requests import infer_conflicts
    document = index_prd('- Ticket fare is 3.\n- Ticket fare is 4.\n- Ticket fare is 5.', revision_id=0)
    llm = JsonLLM([json.dumps({'assessments': [conflict_row(f'C{i:04d}',
        overlap='uncertain' if verdict == 'uncertain' else 'yes',
        compatible='yes' if verdict == 'not_conflict' else 'no')]})
        for i, (pair, verdict) in enumerate(zip(
            [('R0001','R0002'), ('R0001','R0003'), ('R0002','R0003')],
            ('conflict', 'not_conflict', 'uncertain')), 1)])
    ledger = RequestLedger(tmp_path/'trial')
    links = infer_conflicts(llm, document=document, ledger=ledger, max_response_retries=0,
                           output_dir=tmp_path/'conflicts')
    assert len(links) == 1 and links[0]['other_quote'] == '- Ticket fare is 4.'
    assert [r['purpose'] for r in ledger.entries()] == ['kg_conflict'] * 3
    for prompt in llm.prompts:
        payload = json.loads(prompt.split('\nInput JSON:\n')[1])
        assert set(payload) == {'candidate', 'requirements'} and len(payload['requirements']) == 2
    saved = json.loads((tmp_path/'conflicts/assessments.json').read_text())
    assert [row['verdict'] for row in saved] == ['conflict', 'not_conflict', 'uncertain']


def test_conflict_failure_reports_the_assigned_pair_and_retains_checked_mappings(tmp_path):
    from test_kg_pair_review import PairLLM, run_pair_pipeline
    _, _, links, _ = run_pair_pipeline(tmp_path, PairLLM(malformed='C'))
    status = json.loads((tmp_path / 'links/status.json').read_text())
    assert status['status'] == 'partial' and status['mapping']['coverage'] == 1
    pending, = status['unresolved_candidates']
    assert (pending['requirement_id'],pending['other_requirement_id']) == ('R0001','R0002')
    assert len(links) == 2


def test_invalid_json_during_correction_preserves_accepted_and_pending_entries(tmp_path):
    links, _, ledger, _ = run_links(tmp_path, [
        {'links': [implementation(), implementation('R9999')]}, 'not JSON',
        {'repairs': [{'index': 1, 'entry': implementation('R0002')}]}, {'conflicts': []},
    ], retries=2)
    assert [x['requirement_id'] for x in links] == ['R0001', 'R0002']
    rejection = json.loads((tmp_path / 'links/chunk-000/rejection-1.json').read_text())
    assert rejection['accepted_indices'] == [0] and rejection['issues'][0]['index'] == 1
    assert len(ledger.entries()) == 5


def test_other_chunk_symbol_is_rejected_even_when_it_exists_in_structure(tmp_path):
    data = inputs(tmp_path)
    data['structure'].symbols['fare.other'] = {**data['structure'].symbols['fare.pay'], 'id': 'fare.other'}
    # The tokenizer boundary forces one symbol per request. Sorting puts other first.
    def measure(prompt):
        from kg.requests import LINK_RULES
        payload = json.JSONDecoder().raw_decode(prompt[len(LINK_RULES):])[0]
        return {'tokens': 100000 if len(payload['symbols']) > 1 else 100,
                'runtime': {'context_length': 32768}}
    llm = JsonLLM([json.dumps({'links': [implementation()]})])
    llm.runtime = SimpleNamespace(preflight=measure)
    with pytest.raises(ResponseLimitError):
        infer_links(llm, **data, ledger=RequestLedger(tmp_path/'trial'),
                    max_response_retries=0, output_dir=tmp_path/'links')
    rejection = json.loads((tmp_path/'links/chunk-000/rejection-0.json').read_text())
    assert rejection['issues'][0]['field'] == 'symbol_id'
    assert json.loads((tmp_path/'links/chunks.json').read_text())['symbol_ids'] == [['fare.other'], ['fare.pay']]


def test_conflict_stage_rejects_duplicate_pair_with_opposite_verdict(tmp_path):
    from kg.requests import infer_conflicts
    pair = {'candidate_id': 'C0001', 'verdict': 'conflict', 'reason': 'Incompatible claims.'}
    other = {**pair, 'verdict': 'not_conflict'}
    llm = JsonLLM([json.dumps({'assessments': [pair, other]})])
    assert infer_conflicts(llm, document=index_prd('Ticket price 3.\n\nTicket price 4.',revision_id=0),
                           ledger=RequestLedger(tmp_path/'trial'),max_response_retries=0,
                           output_dir=tmp_path/'conflicts') == []
    assert (tmp_path/'conflicts/C0001/rejection-0.json').exists()
    assert json.loads((tmp_path/'conflicts/assessments.json').read_text())[0]['verdict'] == 'unresolved'


def test_reusing_completed_diagnostic_directory_cannot_leave_stale_links(tmp_path):
    _, _, ledger, data = run_links(tmp_path, [{'links': [implementation()]}, {'conflicts': []}])
    before = {p.relative_to(tmp_path/'links'): p.read_bytes() for p in (tmp_path/'links').rglob('*') if p.is_file()}
    with pytest.raises(FileExistsError):
        infer_links(JsonLLM([]), **data, ledger=ledger, max_response_retries=0, output_dir=tmp_path/'links')
    after = {p.relative_to(tmp_path/'links'): p.read_bytes() for p in (tmp_path/'links').rglob('*') if p.is_file()}
    assert before == after
