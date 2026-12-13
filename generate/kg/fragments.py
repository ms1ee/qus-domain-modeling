"""Lossless syntactic views, not a claim that natural language is fully parsed."""
import re


def _delimiters(text):
    stack, quote = [], None
    for i, char in enumerate(text):
        if quote:
            if char == quote and (not i or text[i - 1] != '\\'):
                quote = None
            continue
        if char in ('"', "'", '`') and not (char == "'" and i and text[i - 1].isalnum()):
            quote = char
        elif char in '([{':
            stack.append(char)
        elif char in ')]}':
            if stack:
                stack.pop()
        elif not stack and char in ':;,':
            yield i, char


def fragment_view(view):
    """Keep the full item and context; fragments carry exact character spans."""
    text, offset = view['text'], view.get('start', 0)
    body = re.match(r'^\s*(?:[-*+]\s+|\d+[.)]\s+)?', text).end()
    positions = list(_delimiters(text))
    prefix_end = None
    for pos, char in positions:
        if char == ':':
            label = text[body:pos]
            if (len(label) <= 100 and re.search(r'[A-Za-z]', label)
                    and not text[pos:pos + 3] == '://'
                    and not re.search(r'\b(if|when|unless|while|for|after|before|until|visit)\b', label, re.I)
                    and text[pos + 1:].strip()):
                prefix_end = pos + 1
                body = prefix_end
            break
    cuts = {pos for pos, char in positions if char == ';' and pos >= body}
    if prefix_end:
        first_end = min(cuts, default=len(text))
        commas = [pos for pos, char in positions if char == ',' and body <= pos < first_end]
        starts, ends = [body] + [i + 1 for i in commas], commas + [first_end]
        chunks = [text[a:b].strip() for a, b in zip(starts, ends)]
        # Attribute lists with parenthesized values. Do not split arbitrary prose,
        # conditions, coordinates, quoted text, or a list of values into new rules.
        if commas and all(re.match(r'^[^(),;]+\(', part) for part in chunks):
            cuts.update(commas)
    fragments = []
    boundaries = sorted(cuts) + [len(text)]
    start = body
    for end in boundaries:
        a, b = start, end
        while a < b and text[a].isspace(): a += 1
        while b > a and text[b - 1].isspace(): b -= 1
        if a < b:
            fragments.append({'id': f"{view['id']}.F{len(fragments) + 1:02d}",
                'text': text[a:b], 'start': offset + a, 'end': offset + b})
        start = end + 1
    if not fragments:  # A header/empty-looking item is still visible, not discarded.
        fragments = [{'id': view['id'] + '.F01', 'text': text,
                      'start': offset, 'end': offset + len(text)}]
    context = ({'text': text[:prefix_end], 'start': offset, 'end': offset + prefix_end}
               if prefix_end else None)
    return {**view, 'fragments': fragments, 'fragment_context': context,
            'fragment_policy': 'lossless-syntactic-fragments-v1'}


def list_context(document, rid):
    """Recover list owners; do not import unrelated sibling values as evidence."""
    stack = []
    for item in document.items.values():
        if item['kind'] == 'section':
            stack = []
        match = re.match(r'^(\s*)(?:[-*+]\s+|\d+[.)]\s+)', item['text'])
        indent = len(match[1].expandtabs(4)) if match else -1
        while stack and stack[-1][0] >= indent:
            stack.pop()
        if item['id'] == rid:
            return [{k: parent[k] for k in ('id', 'text', 'start', 'end')} for _, parent in stack]
        if match:
            stack.append((indent, item))
    return []
