"""Restricted PRD operations with root citations and a separate support check."""
from copy import deepcopy
import difflib
import json
from pathlib import Path
import re

from artifacts import write_json
from context import ContextBudgetError, _validation_view
from .schema import EditDecision, EvidenceError, ResponseLimitError
from .sources import index_prd, validate_citation
from .requests import request_json, preflight


def _authority_view(registry, focus):
    words = set(re.findall(r'[A-Za-z]{4,}', focus.lower())) - {
        'with','from','that','this','must','should','each','when','then','only','will','have','return','system'}
    result = []
    for source in registry.sources.values():
        text = source['text']
        spans = [(0, len(text))]
        if source['kind'] == 'provided_data':
            # Retrieve bounded textual evidence. Omitted material is explicitly recorded.
            spans, total = [], 0
            for match in re.finditer(r'[^\n]+', text):
                if words.intersection(re.findall(r'[A-Za-z]{4,}', match.group().lower())):
                    start, end = max(0, match.start()-120), min(len(text), match.end()+120)
                    if spans and start <= spans[-1][1]:
                        start = spans[-1][1]
                    if start >= end or total + end-start > 6000:
                        continue
                    spans.append((start,end)); total += end-start
        result.append({'source_id': source['id'], 'sha256': source['sha256'], 'kind':source['kind'],
                       'length':len(text), 'excerpted':spans != [(0,len(text))],
                       'excerpts':[{'start':a,'end':b,'quote':text[a:b]} for a,b in spans]})
    return result


def build_edit_context(*, document, registry, diagnostic, validation, history, artifacts):
    chosen = diagnostic.selected + diagnostic.conflict_partners
    selected = {rid: document.items[rid] for rid in chosen}
    safe_history = [{k:v for k,v in entry.items() if k in {
        'revision','parent_revision','passed','total','active_revision','active_passed','changed_items',
        'changes','decision','reason'}} for entry in history]
    return {'current_prd':document.text,'expected_prd_hash':document.sha256,
            'selected_items':selected, 'ranking':{rid:diagnostic.rows[rid] for rid in chosen},
            'cutoff_ties':diagnostic.cutoff_ties,
            'paths':[p for p in diagnostic.paths if p['requirement_id'] in chosen],
            'validation':_validation_view(validation,0,2),
            'root_authorities':_authority_view(registry,' '.join(x['text'] for x in selected.values())),
            'diagnostic_artifacts':artifacts, 'history':safe_history}


def validate_edit(proposal, *, document, registry, diagnostic, seen_prd_hashes):
    if not isinstance(proposal,dict):
        raise EvidenceError('Proposal must be a JSON object')
    if proposal.get('status') == 'no_supported_edit':
        return EditDecision(False,'model_declared_insufficient_evidence')
    if (proposal.get('status') != 'edit' or proposal.get('expected_prd_hash') != document.sha256
            or diagnostic.prd_hash != document.sha256):
        raise EvidenceError('Wrong proposal status or stale PRD hash')
    edits = proposal.get('edits')
    if not isinstance(edits,list) or not edits:
        raise EvidenceError('Nonempty edits list required')
    allowed = set(diagnostic.selected + diagnostic.conflict_partners)
    targets, changes, validated = set(), [], []
    for edit in edits:
        if not isinstance(edit,dict) or set(edit) - {'op','target_id','new_text','citations'}:
            raise EvidenceError('Unknown edit fields; arbitrary file paths are not allowed')
        target = edit.get('target_id')
        if target not in allowed or target in targets:
            raise EvidenceError('Edit target not selected or overlapping edits')
        targets.add(target)
        original = document.items[target]
        new_text = edit.get('new_text')
        if not isinstance(new_text,str) or not new_text.strip() or new_text != new_text.strip():
            raise EvidenceError('New text must be a nonempty single PRD block without outer whitespace')
        blocks = index_prd(new_text,revision_id=0)
        if len(blocks.items) != 1 or (edit.get('op') == 'replace_item' and
                next(iter(blocks.items.values()))['kind'] != original['kind']):
            raise EvidenceError('Replacement/insertion must contain one block of the appropriate kind')
        if not isinstance(edit.get('citations'),list) or not edit['citations']:
            raise EvidenceError('Every edit requires root authority citations')
        citations = [validate_citation(registry,c) for c in edit['citations']]
        clean = {**edit,'citations':citations}
        if edit['op'] == 'replace_item':
            changes.append((original['start'],original['end'],new_text))
        elif edit['op'] == 'insert_item':
            changes.append((original['end'],original['end'],'\n\n'+new_text))
        else:
            raise EvidenceError('Only replace_item and insert_item are allowed')
        validated.append(clean)
    text = document.text
    for start,end,value in sorted(changes,reverse=True):
        text = text[:start] + value + text[end:]
    revised = index_prd(text,revision_id=document.revision_id+1,previous=document,edits=validated)
    if revised.sha256 in seen_prd_hashes or revised.sha256 == document.sha256:
        raise EvidenceError('Unchanged or repeated PRD would resample the same input')
    return EditDecision(True,'deterministic_checks_passed',revised,validated,'accepted')


EDIT_RULES = '''Return only JSON. Propose evidence-grounded PRD changes for selected requirement IDs.
Inspect ambiguity, contradictions and missing information without assuming a particular injected defect.
Tests indicate failures, not the correct business rule. Code/domain output is diagnostic, not authority.
Do not infer missing values from generated code, test results, your own knowledge or rejected history.
If conflicting clauses cannot be resolved from allowed evidence, report no_supported_edit.
Output {"status":"no_supported_edit"} when no supported change exists, otherwise:
{"status":"edit","expected_prd_hash":"...","edits":[{"op":"replace_item|insert_item",
"target_id":"selected ID","new_text":"one complete PRD block","citations":[{
"source_id":"...","sha256":"...","start":0,"end":1,"quote":"exact source span"}]}]}.
insert_item inserts immediately after target_id. Preserve all unrelated requirements.
Copy provided root citation coordinates when applicable; never cite derived PRD/code as authority.
'''

VERIFY_RULES = '''Return only {"checks":[{"index":0,"verdict":"supported|unsupported|uncertain","reason":"brief evidence explanation"}]}.
Include exactly one check for EVERY edit index. Check ALL changed claims in the complete old/new text,
not just a proposed justification. A real quotation with unrelated meaning does not support a change.
Do not use your own knowledge to fill gaps. A contradiction between equally supported clauses without
evidence preferring one is uncertain. Only allowed root evidence can establish missing business values.
'''


def propose_prd_revision(llm, *, context, document, registry, diagnostic, seen_prd_hashes,
                         ledger, max_response_retries, output_dir):
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True,exist_ok=True)
    context = deepcopy(context)
    feedback, had_proposal = '', False
    for attempt in range(max_response_retries+1):
        while True:
            prompt = EDIT_RULES + json.dumps(context,ensure_ascii=False) + feedback
            measured = preflight(llm,prompt)
            if measured['fits']:
                break
            if context.get('history'):
                context['history'].pop(0)
            else:
                raise ContextBudgetError('PRD editing mandatory evidence exceeds context budget')
        write_json(output_dir/f'context-{attempt}.json', {**measured,'history_entries':len(context.get('history',[])),
                                                        'data_excerpted':True})
        try:
            proposal = request_json(llm,purpose='prd_edit',prompt=prompt,validate=lambda x:x,ledger=ledger,
                                     max_response_retries=0,output_dir=output_dir/f'edit-{attempt}')
        except ResponseLimitError:
            ledger.event(ledger.last_id,retry=attempt)
            feedback='\nPrevious response invalid. Return the requested JSON object.'
            continue
        had_proposal = True
        edit_request = ledger.last_id
        ledger.event(edit_request,retry=attempt)
        write_json(output_dir/f'proposal-{attempt}.json',proposal)
        try:
            decision = validate_edit(proposal,document=document,registry=registry,diagnostic=diagnostic,
                                     seen_prd_hashes=seen_prd_hashes)
        except (EvidenceError,TypeError,KeyError) as error:
            ledger.event(edit_request,status='evidence_rejected',error=str(error))
            write_json(output_dir/f'deterministic-audit-{attempt}.json',{'accepted':False,'reason':str(error)})
            feedback='\nRejected edit: '+str(error)
            continue
        write_json(output_dir/f'deterministic-audit-{attempt}.json',{'accepted':decision.accepted,'reason':decision.reason})
        if not decision.accepted:
            write_json(output_dir/'decision.json',{'accepted':False,'reason':decision.reason})
            return decision
        cited = sorted({c['source_id'] for e in decision.edits for c in e['citations']})
        verification = {'current_prd':document.text, 'proposed_prd':decision.document.text,
                        'edits':decision.edits,'root_evidence':[
                            {'source_id':sid,'sha256':registry.sources[sid]['sha256'],
                             'citations':[c for e in decision.edits for c in e['citations'] if c['source_id']==sid]}
                            for sid in cited]}
        def validate_verdict(value):
            checks = value.get('checks') if isinstance(value,dict) else None
            if (not isinstance(checks,list) or len(checks)!=len(decision.edits)
                    or any(not isinstance(c,dict) or type(c.get('index')) is not int or
                           c.get('verdict') not in ('supported','unsupported','uncertain') for c in checks)
                    or {c['index'] for c in checks} != set(range(len(decision.edits)))):
                raise EvidenceError('One supported/unsupported/uncertain check per edit index is required')
            return checks
        checks = request_json(llm,purpose='prd_verify',prompt=VERIFY_RULES+json.dumps(verification,ensure_ascii=False),
                    validate=validate_verdict,ledger=ledger,max_response_retries=max_response_retries,
                    output_dir=output_dir/f'verify-{attempt}')
        write_json(output_dir/f'semantic-audit-{attempt}.json',checks)
        if all(c['verdict']=='supported' for c in checks):
            (output_dir/'prd.diff').write_text(''.join(difflib.unified_diff(
                document.text.splitlines(True),decision.document.text.splitlines(True),fromfile='before/PRD.md',
                tofile='after/PRD.md')),encoding='utf-8')
            write_json(output_dir/'decision.json',{'accepted':True,'new_prd_hash':decision.document.sha256})
            return decision
        ledger.event(edit_request,status='evidence_rejected',error='semantic_support_not_established')
        feedback='\nRejected edit: evidence check found unsupported or uncertain claims. Use a different grounded change or no_supported_edit.'
    status = 'no_supported_prd_repair' if had_proposal else 'response_retry_limit'
    result = EditDecision(False,'proposal_attempts_exhausted',status=status)
    write_json(output_dir/'decision.json',{'accepted':False,'reason':result.reason,'status':status})
    return result
