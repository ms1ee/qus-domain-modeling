"""ID-selected evidence and provisional, selectively repaired semantic entries."""
from copy import deepcopy

from artifacts import write_json
from .schema import EvidenceError, digest

LINK_PROTOCOL = 'id-anchors-v2'


class SelectionError(EvidenceError):
    def __init__(self, field, message):
        super().__init__(message)
        self.field = field


def domain_spans(text):
    """Supply exact nonempty line spans; models select IDs, never retype quotes."""
    spans, offset = {}, 0
    for line in text.splitlines(keepends=True):
        quote = line.rstrip('\r\n')
        if quote.strip():
            sid = f'D{len(spans) + 1:04d}'
            spans[sid] = {'id': sid, 'text': quote, 'start': offset,
                          'end': offset + len(quote), 'sha256': digest(text)}
        offset += len(line)
    return spans


def _record(records, identifier, field):
    if not isinstance(identifier, str) or identifier not in records:
        raise SelectionError(field, 'Select an ID supplied in this request: ' + field)
    return records[identifier]


def _requirement_anchor(document, item):
    return {'source_id': 'prd:current', 'revision_id': document.revision_id,
            'sha256': document.sha256, 'start': item['start'], 'end': item['end'],
            'quote': item['text']}


def resolve_selection(entry, *, kind, document, symbols, spans, source_hash):
    """Attach runner-owned anchors. This validates references, not inferred meaning."""
    if not isinstance(entry, dict):
        raise SelectionError('entry', 'An entry must be an object')
    required = ({'kind', 'requirement_id', 'symbol_id', 'concept'} if kind == 'links' else
                {'requirement_id', 'other_requirement_id', 'verdict', 'reason'})
    optional = {'domain_id'} if kind == 'links' else set()
    if required - entry.keys() or entry.keys() - required - optional:
        raise SelectionError('fields', 'Required fields: ' + ', '.join(sorted(required)) +
                             '; optional fields: ' + ', '.join(sorted(optional)) +
                             '. Do not return quotes or source coordinates.')
    item = _record(document.items, entry.get('requirement_id'), 'requirement_id')
    anchors = {'requirement': _requirement_anchor(document, item)}
    result = {**entry, 'prd_quote': item['text'], 'source_anchors': anchors}
    if kind == 'conflicts':
        other = _record(document.items, entry.get('other_requirement_id'), 'other_requirement_id')
        if other['id'] == item['id']:
            raise SelectionError('other_requirement_id', 'A pair must contain two distinct requirements')
        if entry['verdict'] not in ('conflict', 'not_conflict', 'uncertain'):
            raise SelectionError('verdict', 'Use conflict, not_conflict, or uncertain')
        if not isinstance(entry['reason'], str) or not entry['reason'].strip():
            raise SelectionError('reason', 'Give a concise statement of the scoped evidence or uncertainty')
        result.update(kind='conflict', other_quote=other['text'])
        anchors['other_requirement'] = _requirement_anchor(document, other)
        return result
    if entry['kind'] != 'implements':
        raise SelectionError('kind', 'This stage accepts only implements relationships')
    symbol = _record(symbols, entry.get('symbol_id'), 'symbol_id')
    if not isinstance(entry['concept'], str) or not entry['concept'].strip():
        raise SelectionError('concept', 'Name the shared domain concept')
    result['code_quote'] = symbol['text']
    anchors['code'] = {'symbol_id': symbol['id'], 'source_hash': source_hash,
                       'path': symbol.get('path'), 'file_sha256': symbol.get('sha256'),
                       'start_line': symbol.get('start_line'), 'end_line': symbol.get('end_line'),
                       'quote': symbol['text']}
    if 'domain_id' in entry:
        span = _record(spans, entry['domain_id'], 'domain_id')
        result['domain_quote'] = span['text']
        anchors['domain'] = {'source_id': 'domain:current', 'sha256': span['sha256'],
                             'start': span['start'], 'end': span['end'], 'quote': span['text']}
    return result


class LinkSelection:
    """Every slot must be validated or explicitly withdrawn by the model.

    Corrections cannot append, silently remove or rewrite accepted slots. An exhausted stage
    has a diagnostic selection.json but never a return value usable by the graph.
    """
    def __init__(self, *, kind, document, symbols, spans, source_hash, output_dir):
        self.kind, self.document = kind, document
        self.symbols, self.spans, self.source_hash = symbols, spans, source_hash
        self.path = output_dir / 'selection.json'
        self.initialized = False
        self.accepted, self.pending, self.errors = {}, {}, {}
        self.accepted_input, self.withdrawn = {}, {}
        self.slot_count = 0
        self.complete = False

    def _save(self):
        write_json(self.path, {'protocol': LINK_PROTOCOL,
            'status': 'complete' if self.complete else 'incomplete',
            'accepted': self.accepted, 'pending': self.pending, 'errors': self.errors,
            'withdrawn': self.withdrawn,
            'semantic_truth_verified': False})

    def _accept(self, index, entry):
        self.pending[index] = deepcopy(entry)
        try:
            resolved = resolve_selection(entry, kind=self.kind, document=self.document,
                symbols=self.symbols, spans=self.spans, source_hash=self.source_hash)
            if self.kind == 'conflicts':
                pair = {resolved['requirement_id'], resolved['other_requirement_id']}
                if any(pair == {x['requirement_id'], x['other_requirement_id']}
                       for x in self.accepted.values()):
                    raise SelectionError('pair', 'This unordered pair already has an accepted assessment')
        except SelectionError as error:
            self.errors[index] = {'field': error.field, 'reason': str(error)}
        else:
            self.accepted[index] = resolved
            self.accepted_input[index] = deepcopy(entry)
            self.pending.pop(index)
            self.errors.pop(index, None)

    def validate(self, value):
        if not self.initialized:
            if not isinstance(value, dict) or set(value) != {self.kind} or not isinstance(value[self.kind], list):
                raise SelectionError('response', f'Return only an object with a {self.kind} array')
            self.initialized = True
            self.slot_count = len(value[self.kind])
            for index, entry in enumerate(value[self.kind]):
                self._accept(index, entry)
        else:
            if isinstance(value, dict) and set(value) == {self.kind} and isinstance(value[self.kind], list):
                entries = value[self.kind]
                if (len(entries) != self.slot_count or any(entries[i] != raw for i, raw in self.accepted_input.items())
                        or any(entries[i] is not None for i in self.withdrawn)):
                    raise SelectionError('response', 'A full resubmission must preserve slot count and accepted entries exactly')
                value = {'repairs': [{'index': i, 'entry': entries[i]} for i in sorted(self.pending)]}
            if not isinstance(value, dict) or set(value) != {'repairs'} or not isinstance(value['repairs'], list):
                raise SelectionError('response', 'Return a repairs array for the pending indices')
            corrections = value['repairs']
            indices = set()
            # Validate the envelope atomically before accepting any correction.
            for correction in corrections:
                if (not isinstance(correction, dict) or set(correction) not in ({'index', 'entry'}, {'index', 'entry', 'reason'}) or
                        type(correction['index']) is not int or correction['index'] not in self.pending or
                        correction['index'] in indices):
                    raise SelectionError('repairs', 'Each correction must target one distinct pending integer index')
                if correction['entry'] is None:
                    if self.kind != 'links' or not isinstance(correction.get('reason'), str) or not correction['reason'].strip():
                        raise SelectionError('repairs', 'Withdrawing an unsupported link requires entry=null and a nonempty reason')
                elif set(correction) != {'index', 'entry'}:
                    raise SelectionError('repairs', 'A replacement uses only index and entry')
                indices.add(correction['index'])
            for correction in corrections:
                index = correction['index']
                if correction['entry'] is None:
                    self.withdrawn[index] = {'entry': self.pending.pop(index), 'reason': correction['reason'],
                                             'previous_error': self.errors.pop(index)}
                else:
                    self._accept(index, correction['entry'])
        self.complete = not self.pending
        self._save()
        if self.pending:
            raise SelectionError('entries', f'{len(self.pending)} entries still need correction')
        return [self.accepted[i] for i in sorted(self.accepted)]

    def feedback(self, error):
        self._save()
        fields = ('kind', 'requirement_id', 'symbol_id', 'concept', 'domain_id',
                  'other_requirement_id', 'verdict', 'reason')
        issues = []
        for index, entry in sorted(self.pending.items()):
            # Full rejected entries stay in the artifact. The prompt needs IDs and
            # diagnostics, not arbitrary extra fields or duplicated model quotations.
            preview = {k: entry[k] for k in fields if k in entry} if isinstance(entry, dict) else entry
            issues.append({'index': index, 'entry': preview, **self.errors[index]})
        return {'reason': str(error), 'field': getattr(error, 'field', 'response'),
                'accepted_indices': sorted(self.accepted), 'issues': issues,
                'accepted_entries': self.accepted_input, 'withdrawn_indices': sorted(self.withdrawn),
                'required_response': ('{"repairs":[{"index":<pending index>,"entry":<corrected entry>}]}'
                    if self.initialized else '{"' + self.kind + '":[<entries>]}'),
                'instructions': ('Correct only pending entries using the supplied IDs and source text. '
                    'Accepted entries are retained. Missing corrections do not delete unresolved entries. '
                    'If an unsupported link cannot be grounded, explicitly withdraw that pending slot with '
                    '{"index":n,"entry":null,"reason":"why no supplied reference supports the proposal"}. '
                    'Withdrawal means untraced/unknown, never proven unrelated. '
                    'A full array is accepted only with the same slot count and byte-equivalent accepted entry values. '
                    'Do not return quotes or a patch.')}
