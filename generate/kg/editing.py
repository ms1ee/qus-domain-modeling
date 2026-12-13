"""Restricted PRD operations with root citations and a separate support check."""
from copy import deepcopy
import difflib
import json
from pathlib import Path
import re

from artifacts import write_json
from context import ContextBudgetError, _validation_view
from .schema import EditDecision, EvidenceError, ResponseLimitError, digest
from .sources import index_prd, validate_citation
from .requests import request_json, preflight
from .compact import compact_edit_context, compact_verification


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
    index = 0
    for source in result:
        for excerpt in source['excerpts']:
            index += 1
            excerpt['evidence_id'] = f'E{index:04d}'
    return result


def build_edit_context(*, document, registry, diagnostic, validation, history, artifacts):
    if diagnostic.prd_hash != document.sha256:
        raise EvidenceError('KG feedback and PRD describe different revisions')
    chosen = diagnostic.selected + diagnostic.conflict_partners
    selected = {rid: document.items[rid] for rid in chosen}
    safe_history = [{k:v for k,v in entry.items() if k in {
        'revision','parent_revision','passed','total','active_revision','active_passed','changed_items',
        'changes','decision','reason'}} for entry in history]
    return {'current_prd':document.text,'expected_prd_hash':document.sha256,
            'selected_items':selected, 'ranking':{rid:diagnostic.rows[rid] for rid in chosen},
            'cutoff_ties':diagnostic.cutoff_ties,
            'included_ties':diagnostic.included_ties, 'selection_policy':diagnostic.selection_policy,
            'paths':[p for p in diagnostic.paths if p['requirement_id'] in chosen],
            'conflict_evidence':deepcopy(diagnostic.conflict_evidence),
            'mapping_evidence':deepcopy(diagnostic.mapping_evidence),
            'validation':_validation_view(validation,0,2),
            'root_authorities':_authority_view(registry,' '.join(x['text'] for x in selected.values())),
            'diagnostic_artifacts':artifacts, 'history':safe_history}


def canonical_prd(text):
    """Normalize prose layout only; preserve indentation, literals, code and hard breaks."""
    lines, fence, blank = [], None, False
    for line in text.splitlines():
        marker=re.match(r'^ {0,3}(`{3,}|~{3,})',line)
        if marker:
            value=marker.group(1)
            closes=fence and value[0]==fence[0] and len(value)>=len(fence) and not line[marker.end():].strip()
            fence=None if closes else (fence or value)
            lines.append(line);blank=False
            continue
        if fence or line.startswith(('    ','\t')):
            lines.append(line);blank=False
            continue
        if not line.strip():
            if not blank:
                lines.append('')
            blank=True
            continue
        blank=False
        leading=re.match(r'^ *',line).group()
        trailing='  ' if line.endswith('  ') else ''
        body=line[len(leading):].rstrip(' ')
        # Whitespace inside code spans or quoted strings can be part of a required literal.
        parts=re.split(r'(`+[^`]*`+|"[^"\n]*"|\x27[^\x27\n]*\x27)',body)
        body=''.join(part if i%2 else re.sub(r'[ \t]+',' ',part) for i,part in enumerate(parts))
        lines.append(leading+body+trailing)
    return '\n'.join(lines).strip('\n')


def validate_edit_envelope(proposal):
    if not isinstance(proposal,dict):
        raise EvidenceError('Proposal must be a JSON object')
    if proposal.get('status') == 'no_supported_edit':
        if set(proposal)-{'status','reason'}:
            raise EvidenceError('no_supported_edit must not contain operations')
        return proposal
    if (proposal.get('status')!='edit' or set(proposal)!={'status','expected_prd_hash','edits'}
            or not isinstance(proposal.get('expected_prd_hash'),str)
            or not isinstance(proposal.get('edits'),list) or not proposal['edits']):
        raise EvidenceError('Expected edit status, expected_prd_hash and a nonempty edits array')
    for edit in proposal['edits']:
        if (not isinstance(edit,dict) or set(edit)!={'op','target_id','new_text','citations'}
                or edit.get('op') not in ('replace_item','insert_item')
                or not isinstance(edit.get('target_id'),str) or not isinstance(edit.get('new_text'),str)
                or not isinstance(edit.get('citations'),list) or not edit['citations']):
            raise EvidenceError('Invalid edit operation schema')
        for citation in edit['citations']:
            if (not isinstance(citation,dict) or
                    any(not isinstance(citation.get(k),str) or not citation[k].strip()
                        for k in ('source_id','sha256','quote','claim')) or
                    any(type(citation.get(k)) is not int for k in ('start','end'))):
                raise EvidenceError('Citations require source/hash/span/quote and a nonempty supported claim')
    return proposal


def resolve_edit_citations(proposal, context):
    """Expand selected root excerpts; still run the existing span/hash/support checks.

    Legacy explicit citations remain validated for callers using the canonical schema.
    Model-selected IDs cannot override the runner's quote, coordinates or source hash.
    """
    proposal = deepcopy(proposal)
    catalog = {excerpt['evidence_id']: {
        'source_id': source['source_id'], 'sha256': source['sha256'],
        **{key: excerpt[key] for key in ('start','end','quote')}}
        for source in context.get('root_authorities', []) for excerpt in source.get('excerpts', [])
        if 'evidence_id' in excerpt}
    if isinstance(proposal,dict) and isinstance(proposal.get('edits'),list):
        for edit in proposal['edits']:
            if not isinstance(edit,dict) or not isinstance(edit.get('citations'),list):
                continue
            citations=[]
            for citation in edit['citations']:
                if isinstance(citation,dict) and 'evidence_id' in citation:
                    if (set(citation)!={'evidence_id','claim'} or
                            not isinstance(citation['evidence_id'],str) or citation['evidence_id'] not in catalog):
                        raise EvidenceError('Select a supplied root evidence_id and claim only')
                    citation={**catalog[citation['evidence_id']], 'claim':citation['claim']}
                citations.append(citation)
            edit['citations']=citations
    return validate_edit_envelope(proposal)


def validate_edit(proposal, *, document, registry, diagnostic, seen_prd_hashes,
                  seen_canonical_hashes=()):
    validate_edit_envelope(proposal)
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
        # Leading Markdown indentation is part of the indexed block. Never trim or add it for the model.
        indent = re.match(r'[ \t]*', original['text'])[0]
        if not isinstance(new_text,str) or not new_text.strip() or new_text != indent + new_text.strip():
            raise EvidenceError(f'{target}: preserve exact target indentation {indent!r} and provide '
                                'a nonempty single PRD block without other outer whitespace')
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
    normalized=digest(canonical_prd(revised.text))
    if normalized==digest(canonical_prd(document.text)) or normalized in seen_canonical_hashes:
        raise EvidenceError('Layout-equivalent or repeated PRD would resample the same input')
    return EditDecision(True,'deterministic_checks_passed',revised,validated,'accepted')


_EDIT_PREFIX = '''Return only JSON. Propose evidence-grounded PRD changes for selected requirement IDs.
Inspect ambiguity, contradictions and missing information without assuming a particular injected defect.
Tests indicate failures, not the correct business rule. Code/domain output is diagnostic, not authority.
conflict_evidence and mapping_evidence contain LLM-inferred hypotheses with source anchors and
structured conditions/responsibilities. They identify why items were selected; they do not prove
a defect or authorize a replacement value. Check their original texts and root evidence independently.
Do not infer missing values from generated code, test results, your own knowledge or rejected history.
If conflicting clauses cannot be resolved from allowed evidence, report no_supported_edit.
Output {"status":"no_supported_edit"} when no supported change exists, otherwise:
{"status":"edit","expected_prd_hash":"...","edits":[{"op":"replace_item|insert_item",
"target_id":"selected ID","new_text":"one complete PRD block","citations":[{
'''
_EDIT_SUFFIX = '''Make a substantive clarification, correction or explicit supported addition; layout-only edits are rejected.
Select supplied evidence IDs only. The runner attaches exact root quotes, offsets and hashes;
do not retype or calculate them. Never cite derived PRD/code as authority. A rejected proposal in
correction feedback is not evidence; correct the named validation problem using allowed root material.
'''

# Keep the v11 wording for the uncompressed token baseline. Only EDIT_RULES is sent to the model.
ORIGINAL_EDIT_RULES = _EDIT_PREFIX + '''"evidence_id":"E0001 from root_authorities.excerpts",
"claim":"the changed claim this citation supports"}]}]}.
insert_item inserts immediately after target_id. Preserve all unrelated requirements.
new_text must have no leading/trailing whitespace or trailing newline; preserve the block kind.
''' + _EDIT_SUFFIX

EDIT_RULES = _EDIT_PREFIX + '''"evidence_id":"E0001",
"claim":"the changed claim this citation supports"}]}]}.
Use an exact evidence_id from root_authorities.excerpts. State which source facts support the change.
insert_item inserts immediately after target_id. Preserve all unrelated requirements.
In new_text preserve the target's exact leading indentation and block kind. No other outer whitespace
or trailing newline is allowed.
''' + _EDIT_SUFFIX + '''Read current_prd in order. Each {"item_id":ID} stands for the exact text
in selected_items[ID].text. A root excerpt with quote_ref=current_prd refers to this whole document.
Within an item's provenance, item.text refers to that item's exact text. Each path applies to every
listed requirement_id. For a new citation output only evidence_id and claim, never a reference object.
'''

VERIFY_RULES = '''Return only {"checks":[{"index":0,"verdict":"supported|unsupported|uncertain",
"change_kind":"clarification|correction|addition|format_only|no_change","reason":"brief evidence explanation"}]}.
Include exactly one check for EVERY edit index. Check ALL changed claims in the complete old/new text,
not just a proposed justification. A real quotation with unrelated meaning does not support a change.
Do not use your own knowledge to fill gaps. A contradiction between equally supported clauses without
evidence preferring one is uncertain. Only allowed root evidence can establish missing business values.
Check the independent root_authorities, including surrounding context and conflicting original clauses.
The current/proposed PRD and claims in citations are derived proposals, not independent authority.
If excerpted data provides insufficient context to interpret a quote, mark uncertain.
Explain the substantive clarification/correction/addition. Whitespace/reformatting is format_only;
semantic restatement with no clarification is no_change. Neither permits another code sample.
quote_ref=current_prd means the exact full current PRD is also the original PRD.
Citation quote_ref objects refer to the specified root source and zero-based excerpt_index.
'''


def _verification_authorities(registry, edits):
    """Verifier-selected root context; never rely on the model's cropped quotation alone."""
    result=[]
    for source in registry.sources.values():
        text=source['text']
        if source['kind']!='provided_data' or len(text)<=6000:
            spans=[(0,len(text))]
        else:
            citations=[c for e in edits for c in e['citations'] if c['source_id']==source['id']]
            spans=[]
            for c in sorted(citations,key=lambda x:x['start']):
                start,end=max(0,c['start']-500),min(len(text),c['end']+500)
                if spans and start<=spans[-1][1]:
                    spans[-1]=(spans[-1][0],max(spans[-1][1],end))
                else:
                    spans.append((start,end))
        result.append({'source_id':source['id'],'sha256':source['sha256'],'kind':source['kind'],
            'excerpted':spans!=[(0,len(text))], 'length':len(text),
            'excerpts':[{'start':a,'end':b,'quote':text[a:b]} for a,b in spans]})
    return result


def prepare_edit_request(llm, context, feedback, audit_path):
    """Measure the old and actual prompts before sending anything. Persist overflows too."""
    original = preflight(llm, ORIGINAL_EDIT_RULES + json.dumps(context, ensure_ascii=False) + feedback)
    compact = compact_edit_context(context)
    initial_history = len(compact.get('history', []))
    while True:
        prompt = EDIT_RULES + json.dumps(compact, ensure_ascii=False, separators=(',', ':')) + feedback
        measured = preflight(llm, prompt)
        if measured['fits'] or not compact.get('history'):
            break
        compact['history'].pop(0)
    audit = {**measured, 'original_tokens':original['rendered_tokens'],
             'selected_count':len(compact.get('selected_items', {})),
             'path_count':len(context.get('paths', [])), 'path_groups':len(compact.get('paths', [])),
             'history_entries':len(compact.get('history', [])), 'original_history_entries':initial_history,
             'data_excerpted':any(s.get('kind')=='provided_data' and s.get('excerpted')
                                  for s in context.get('root_authorities', []))}
    write_json(audit_path, audit)
    print(f'  [KG] edit tokens {audit["original_tokens"]} -> {audit["rendered_tokens"]} '
          f'/ {audit["input_budget"]}, targets={audit["selected_count"]}', flush=True)
    if not measured['fits']:
        raise ContextBudgetError(f'PRD editing mandatory evidence exceeds context budget '
                                 f'({measured["rendered_tokens"]}/{measured["input_budget"]})')
    return prompt


def propose_prd_revision(llm, *, context, document, registry, diagnostic, seen_prd_hashes,
                         ledger, max_response_retries, output_dir, seen_canonical_hashes=()):
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True,exist_ok=True)
    feedback, had_proposal = '', False
    for attempt in range(max_response_retries+1):
        prompt = prepare_edit_request(llm, context, feedback, output_dir/f'context-{attempt}.json')
        try:
            raw, proposal = request_json(llm,purpose='prd_edit',prompt=prompt,
                                     validate=lambda value: (value, resolve_edit_citations(value,context)),ledger=ledger,
                                     max_response_retries=0,output_dir=output_dir/f'edit-{attempt}')
        except ResponseLimitError:
            ledger.event(ledger.last_id,retry=attempt)
            rejection_path=output_dir/f'edit-{attempt}/rejection-0.json'
            rejection=json.loads(rejection_path.read_text()) if rejection_path.exists() else {}
            feedback='\nCorrection request '+str(attempt+1)+': '+json.dumps(rejection,ensure_ascii=False)
            feedback+='\nReturn the complete requested JSON object using the supplied evidence IDs.'
            continue
        had_proposal = True
        edit_request = ledger.last_id
        ledger.event(edit_request,retry=attempt,prd_edit_proposal=proposal['status']=='edit')
        write_json(output_dir/f'proposal-{attempt}.json',proposal)
        try:
            decision = validate_edit(proposal,document=document,registry=registry,diagnostic=diagnostic,
                                     seen_prd_hashes=seen_prd_hashes,seen_canonical_hashes=seen_canonical_hashes)
        except (EvidenceError,TypeError,KeyError) as error:
            ledger.event(edit_request,status='evidence_rejected',error=str(error))
            write_json(output_dir/f'deterministic-audit-{attempt}.json',{'accepted':False,'reason':str(error)})
            feedback=('\nCorrection request '+str(attempt+1)+':\n'+json.dumps({
                'error':str(error),'rejected_proposal':raw},ensure_ascii=False)+
                '\nCorrect the named validation problem. Return the complete JSON proposal.')
            continue
        write_json(output_dir/f'deterministic-audit-{attempt}.json',{'accepted':decision.accepted,'reason':decision.reason})
        if not decision.accepted:
            write_json(output_dir/'decision.json',{'accepted':False,'reason':decision.reason})
            return decision
        verification = {'current_prd':document.text, 'proposed_prd':decision.document.text,
                        'edits':decision.edits,'root_authorities':_verification_authorities(registry,decision.edits)}
        def validate_verdict(value):
            checks = value.get('checks') if isinstance(value,dict) else None
            if (not isinstance(checks,list) or len(checks)!=len(decision.edits)
                    or any(not isinstance(c,dict) or type(c.get('index')) is not int or
                           c.get('verdict') not in ('supported','unsupported','uncertain') or
                           c.get('change_kind') not in ('clarification','correction','addition','format_only','no_change') or
                           not isinstance(c.get('reason'),str) or not c['reason'].strip() for c in checks)
                    or {c['index'] for c in checks} != set(range(len(decision.edits)))):
                raise EvidenceError('One supported/unsupported/uncertain check per edit index is required')
            return checks
        checks = request_json(llm,purpose='prd_verify',prompt=VERIFY_RULES+json.dumps(
                    compact_verification(verification), ensure_ascii=False, separators=(',', ':')),
                    validate=validate_verdict,ledger=ledger,max_response_retries=max_response_retries,
                    output_dir=output_dir/f'verify-{attempt}')
        write_json(output_dir/f'semantic-audit-{attempt}.json',checks)
        if all(c['verdict']=='supported' and c['change_kind'] in ('clarification','correction','addition') for c in checks):
            (output_dir/'prd.diff').write_text(''.join(difflib.unified_diff(
                document.text.splitlines(True),decision.document.text.splitlines(True),fromfile='before/PRD.md',
                tofile='after/PRD.md')),encoding='utf-8')
            write_json(output_dir/'decision.json',{'accepted':True,'new_prd_hash':decision.document.sha256})
            ledger.event(edit_request,prd_edit_accepted=True)
            return decision
        ledger.event(edit_request,status='evidence_rejected',error='semantic_support_not_established')
        feedback='\nRejected edit: evidence check found unsupported or uncertain claims. Use a different grounded change or no_supported_edit.'
    status = 'no_supported_prd_repair' if had_proposal else 'response_retry_limit'
    result = EditDecision(False,'proposal_attempts_exhausted',status=status)
    write_json(output_dir/'decision.json',{'accepted':False,'reason':result.reason,'status':status})
    return result
