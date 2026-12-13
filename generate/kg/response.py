"""Conservative recovery for terminal JSON delimiters in KG answers."""
from collections import Counter
import json

from .schema import EvidenceError


def _unique_keys(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise EvidenceError('Duplicate JSON key: ' + key)
        result[key] = value
    return result


def _invalid_constant(value):
    raise EvidenceError('Invalid JSON number: ' + value)


def _terminal_fix(text):
    # The prefix, including all strings, values and internal delimiters, is immutable.
    prefix = text.rstrip(' \n\r\t]}')
    if not prefix.lstrip().startswith('{'):
        return None
    actual = ''.join(text[len(prefix):].split())
    closing = {'{': '}', '[': ']'}
    stack = []
    quoted = escaped = False
    for char in prefix:
        if quoted:
            if escaped:
                escaped = False
            elif char == '\\':
                escaped = True
            elif char == '"':
                quoted = False
        elif char == '"':
            quoted = True
        elif char in closing:
            stack.append(closing[char])
        elif char in ']}':
            if not stack or stack.pop() != char or not stack:
                return None
    expected = ''.join(reversed(stack))
    # Reorder existing closers or discard one redundant closer. Never invent a missing one.
    if (quoted or not expected or actual == expected or len(actual) > len(expected) + 1
            or Counter(expected) - Counter(actual)):
        return None
    return prefix + expected


def decode_response(text, *, allow_recovery):
    def parse(raw):
        return json.loads(raw, object_pairs_hook=_unique_keys, parse_constant=_invalid_constant)

    try:
        return parse(text), None
    except json.JSONDecodeError as error:
        fixed = _terminal_fix(text) if allow_recovery else None
        if fixed is None:
            raise
        return parse(fixed), {'method': 'terminal_delimiters', 'original_error': str(error),
                              'corrected_response': fixed}
