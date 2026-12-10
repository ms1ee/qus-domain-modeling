"""Stateless, bounded JSON requests with durable per-request accounting."""
from copy import deepcopy
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import time

from artifacts import write_json
from context import ContextBudgetError
from llm import request_completion
from .schema import EvidenceError, ResponseLimitError
from .graph import validate_links


def now():
    return datetime.now(timezone.utc).isoformat()


class RequestLedger:
    def __init__(self, trial_dir):
        self.root = Path(trial_dir)
        self.root.mkdir(parents=True, exist_ok=True)
        self.path = self.root / 'requests.jsonl'
        self.last_id = None

    def event(self, request_id, **fields):
        value = {'request_id': request_id, **fields}
        with self.path.open('a', encoding='utf-8') as stream:
            stream.write(json.dumps(value, ensure_ascii=False) + '\n')
            stream.flush()
            os.fsync(stream.fileno())

    def entries(self):
        records = {}
        if self.path.exists():
            lines=self.path.read_text(encoding='utf-8').splitlines(keepends=True)
            for i,line in enumerate(lines):
                try:
                    event = json.loads(line)
                except ValueError:
                    if i==len(lines)-1 and not line.endswith('\n'):
                        break  # A torn finish leaves the durable start as usage-unknown.
                    raise
                records.setdefault(event['request_id'], {}).update(event)
        return list(records.values())

    def completion(self, llm, prompt, *, purpose, retry=0, cache=True):
        request_id = f'{len(self.entries()):05d}-{purpose}'
        self.last_id = request_id
        directory = self.root / 'calls' / request_id
        directory.mkdir(parents=True)
        (directory / 'prompt.txt').write_text(prompt, encoding='utf-8')
        self.event(request_id, purpose=purpose, status='started', retry=retry, usage=None,
                   started_at=now(), llm_seconds=None, settings=deepcopy(getattr(llm, 'settings', {})))
        started = time.monotonic()
        try:
            text, usage = request_completion(llm, prompt, cache=cache)
        except BaseException as error:
            error.kg_request_stage = purpose
            usage = getattr(error, 'request_usage', None)
            self.event(request_id, status='api_error', usage=usage, error=str(error),
                       llm_seconds=time.monotonic() - started, finished_at=now())
            write_json(directory / 'usage.json', usage)
            raise
        (directory / 'response.txt').write_text(text, encoding='utf-8')
        write_json(directory / 'usage.json', usage)
        self.event(request_id, status='complete', usage=usage, llm_seconds=time.monotonic() - started,
                   finished_at=now())
        return text, usage


def preflight(llm, prompt):
    if not hasattr(llm, 'runtime'):
        return {'rendered_tokens': None, 'input_budget': None, 'fits': True}
    measured = llm.runtime.preflight(prompt)
    api = getattr(llm, 'profile', {}).get('api', {})
    budget = measured['runtime']['context_length'] - api.get('output_reserve_tokens', 8192) - api.get('template_margin_tokens', 1024)
    return {'rendered_tokens': measured['tokens'], 'input_budget': budget,
            'fits': measured['tokens'] <= budget}


def request_json(llm, *, purpose, prompt, validate, ledger, max_response_retries, output_dir):
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    feedback = ''
    for retry in range(max_response_retries + 1):
        current = prompt + feedback
        context = preflight(llm, current)
        write_json(output_dir / f'context-{retry}.json', context)
        if not context['fits']:
            raise ContextBudgetError(f'{purpose} mandatory input exceeds context budget')
        text, usage = ledger.completion(llm, current, purpose=purpose, retry=retry)
        try:
            if not text.strip() or not usage.get('response_complete', usage.get('stop_reason') in (None,'stop','end_turn','stop_sequence')):
                raise EvidenceError('Empty or incomplete JSON response')
            value = json.loads(text)
            result = validate(value)
            write_json(output_dir / f'response-{retry}.json', value)
            return result
        except (ValueError, TypeError, KeyError) as error:
            ledger.event(ledger.last_id, status='format_error', error=str(error))
            write_json(output_dir / f'rejection-{retry}.json', {'reason': str(error)})
            feedback = '\nThe previous response was rejected: ' + str(error) + '\nReturn only valid JSON in the requested schema.'
    raise ResponseLimitError(purpose)


LINK_RULES = '''Return only a JSON object with a "links" array. Infer traceability, not correctness.
Every implementation link must have kind="implements", requirement_id, symbol_id, concept,
prd_quote (verbatim nonempty substring of that requirement), code_quote (verbatim substring of that symbol).
Conflict links have kind="conflict", requirement_id, other_requirement_id, prd_quote, other_quote.
Implementation links may also include domain_quote, a verbatim nonempty substring of the provided domain model.
Do not invent IDs or quotes. Omit uncertain associations. An empty links array is permitted.
Domain model and code are diagnostic artifacts, not normative authorities. Use only the provided material.
'''


def infer_links(llm, *, document, structure, domain_model, registry, ledger, max_response_retries, output_dir):
    base = {'requirements': [{k: v for k, v in item.items() if k != 'citations'}
                             for item in document.items.values()],
            'domain_model': domain_model, 'interface': registry.sources['interface']['text']}
    def render(symbols):
        return LINK_RULES + json.dumps({**base, 'symbols': symbols}, ensure_ascii=False)
    if not preflight(llm, render({}))['fits']:
        raise ContextBudgetError('KG requirement/domain input exceeds context budget')
    chunks, current = [], {}
    for sid, symbol in sorted(structure.symbols.items()):
        proposed = {**current, sid: symbol}
        if preflight(llm, render(proposed))['fits']:
            current = proposed
        else:
            if current:
                chunks.append(current)
            current = {sid: symbol}
            if not preflight(llm, render(current))['fits']:
                raise ContextBudgetError('KG code symbol exceeds context budget: ' + sid)
    if current or not chunks:
        chunks.append(current)
    output_dir = Path(output_dir)
    write_json(output_dir / 'chunks.json', {'symbol_ids': [list(c) for c in chunks], 'omissions': []})
    links, seen = [], set()
    for index, chunk in enumerate(chunks):
        def validate(value):
            if not isinstance(value, dict) or set(value) != {'links'}:
                raise EvidenceError('Expected a JSON object with only links')
            accepted = validate_links(value['links'], document, structure, domain_model)
            if any(l.get('kind') == 'implements' and l['symbol_id'] not in chunk for l in accepted):
                raise EvidenceError('Symbol was not included in this request')
            return accepted
        received = request_json(llm, purpose='kg_link', prompt=render(chunk), validate=validate,
                                 ledger=ledger, max_response_retries=max_response_retries,
                                 output_dir=output_dir / f'chunk-{index:03d}')
        for link in received:
            key = json.dumps(link, sort_keys=True)
            if key not in seen:
                seen.add(key)
                links.append(link)
    return links
