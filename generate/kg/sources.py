"""Allow-listed authorities and lossless PRD block anchors."""
from collections import defaultdict, deque
from pathlib import Path
import re

from .schema import EvidenceError, PRDDocument, SourceRegistry, digest


def build_registry(selected_prd: Path, interface: str, provided_dir: Path | None) -> SourceRegistry:
    selected_prd = Path(selected_prd)
    if selected_prd.is_symlink():
        raise EvidenceError('Selected PRD must not be a symlink')
    texts = {'prd:initial': ('requirement', selected_prd.read_text(encoding='utf-8')),
             'interface': ('interface', interface)}
    if provided_dir is not None:
        provided_dir = Path(provided_dir)
        if provided_dir.is_symlink():
            raise EvidenceError('Provided input directory must not be a symlink')
        if provided_dir.exists():
            for path in sorted(provided_dir.rglob('*')):
                if path.is_symlink():
                    raise EvidenceError('Provided input must not contain symlinks')
                if path.is_file():
                    try:
                        text = path.read_text(encoding='utf-8')
                    except UnicodeError:
                        continue  # Binary input is not textual authority.
                    texts['data:' + path.relative_to(provided_dir).as_posix()] = ('provided_data', text)
    return SourceRegistry({key: {'id': key, 'kind': kind, 'text': text, 'sha256': digest(text)}
                           for key, (kind, text) in texts.items()})


def _blocks(text):
    """Offsets are Unicode character offsets; hashes cover UTF-8 content."""
    lines = text.splitlines(keepends=True)
    offset, start, end = 0, None, None
    for line in lines:
        trimmed = line.rstrip('\r\n')
        special = bool(re.match(r'^\s*(?:#{1,6}\s|[-*+]\s|\d+[.)]\s|\|)', trimmed))
        if not trimmed.strip() or special:
            if start is not None:
                yield start, end, 'item'
                start = end = None
            if trimmed.strip() and not re.fullmatch(r'\s*\|?[ :|\-]+\|?\s*', trimmed):
                yield offset, offset + len(trimmed), 'section' if re.match(r'^#{1,6}\s', trimmed) else 'item'
        else:
            if start is None:
                start = offset
            end = offset + len(trimmed)
        offset += len(line)
    if start is not None:
        yield start, end, 'item'


def index_prd(text: str, *, revision_id: int, previous=None, edits=None) -> PRDDocument:
    available, next_id, replacements = defaultdict(deque), 1, {}
    if previous:
        for item in previous.items.values():
            available[(item['kind'], item['text'])].append(item)
            next_id = max(next_id, int(item['id'][1:]) + 1)
        for edit in edits or []:
            if edit['op'] == 'replace_item':
                replacements[edit['new_text']] = edit
    used, items, parent = set(), {}, None
    for start, end, kind in _blocks(text):
        value, old, edit = text[start:end], None, replacements.get(text[start:end])
        if edit and edit['target_id'] not in used:
            old = previous.items[edit['target_id']]
        else:
            while available[(kind, value)] and available[(kind, value)][0]['id'] in used:
                available[(kind, value)].popleft()
            if available[(kind, value)]:
                old = available[(kind, value)].popleft()
        if old:
            identifier = old['id']
        else:
            identifier = f'R{next_id:04d}'
            next_id += 1
        used.add(identifier)
        citations = edit.get('citations', []) if edit else (old or {}).get('citations', [])
        if not previous:
            citations = [{'source_id': 'prd:initial', 'sha256': digest(text),
                          'start': start, 'end': end, 'quote': value}]
        if not old and previous:
            insert = next((e for e in edits or [] if e['op'] == 'insert_item' and e['new_text'] == value), {})
            citations = insert.get('citations', citations)
        items[identifier] = {'id': identifier, 'kind': kind, 'text': value, 'start': start,
                             'end': end, 'parent_id': parent, 'citations': citations}
        if kind == 'section':
            parent = identifier
    return PRDDocument(revision_id, text, digest(text), items)


def validate_citation(registry: SourceRegistry, citation: dict) -> dict:
    if not isinstance(citation, dict):
        raise EvidenceError('Citation must be an object')
    source = registry.sources.get(citation.get('source_id'))
    if source is None or citation.get('sha256') != source['sha256']:
        raise EvidenceError('Citation is not an allowed current root authority')
    start, end, quote = citation.get('start'), citation.get('end'), citation.get('quote')
    if (type(start) is not int or type(end) is not int or not 0 <= start < end <= len(source['text'])
            or not isinstance(quote, str) or source['text'][start:end] != quote):
        raise EvidenceError('Citation span/quote does not match its authority')
    return {key: citation[key] for key in ('source_id', 'sha256', 'start', 'end', 'quote')}
