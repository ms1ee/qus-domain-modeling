"""Allow-listed authorities and lossless PRD block anchors."""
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
    next_id, anchors = 1, {}
    if previous:
        operations = []
        replacements = {}
        for edit in edits or []:
            old = previous.items[edit['target_id']]
            if edit['op'] == 'replace_item':
                operations.append((old['start'], old['end'], edit['new_text'], edit))
                replacements[old['id']] = edit
            elif edit['op'] == 'insert_item':
                operations.append((old['end'], old['end'], '\n\n' + edit['new_text'], edit))
            else:
                raise EvidenceError('Unsupported lineage operation')
        expected = previous.text
        for start, end, value, _ in sorted(operations, key=lambda x: x[:2], reverse=True):
            expected = expected[:start] + value + expected[end:]
        if text != expected:
            raise EvidenceError('PRD contains changes outside the declared lineage operations')
        def shift(position):
            return sum(len(value) - (end-start) for start,end,value,_ in operations
                       if end <= position and start < position)
        for item in previous.items.values():
            next_id = max(next_id, int(item['id'][1:]) + 1)
            edit = replacements.get(item['id'])
            value = edit['new_text'] if edit else item['text']
            start = item['start'] + shift(item['start'])
            anchors[(start, start+len(value))] = (item, edit)
        for start,end,value,edit in sorted(operations, key=lambda x: x[:2]):
            if edit['op'] == 'insert_item':
                offset = start + sum(len(v)-(b-a) for a,b,v,_ in operations
                                     if b <= start and a < start) + 2
                anchors[(offset, offset+len(edit['new_text']))] = (None,edit)
    items, parent = {}, None
    for start, end, kind in _blocks(text):
        value = text[start:end]
        if previous and (start,end) not in anchors:
            raise EvidenceError('PRD block boundaries changed outside supported operations')
        old,edit = anchors.get((start,end),(None,None))
        if old:
            identifier = old['id']
        else:
            identifier = f'R{next_id:04d}'
            next_id += 1
        citations = edit.get('citations', []) if edit else (old or {}).get('citations', [])
        if not previous:
            citations = [{'source_id': 'prd:initial', 'sha256': digest(text),
                          'start': start, 'end': end, 'quote': value, 'claim':value}]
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
    return {key: citation[key] for key in ('source_id', 'sha256', 'start', 'end', 'quote','claim')
            if key in citation}
