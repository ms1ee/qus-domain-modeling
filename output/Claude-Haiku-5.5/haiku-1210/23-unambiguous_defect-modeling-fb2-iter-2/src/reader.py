"""Lexical analysis and parsing of PyCombinator source text."""

import re

from src.buffer import Buffer
from src.expr import Literal, Name, CallExpr, LambdaExpr

DELIMITERS = ('(', ')', ',', ':')
KEYWORDS = ('lambda',)
OPERATORS = ('+', '-', '*', '/', '//', '%', '**')

_NUMERAL_RE = re.compile(
    r'[+-]?(?:[0-9]+\.?[0-9]*|\.[0-9]+)(?:[eE][+-]?[0-9]+)?'
)


def _is_digit(ch):
    return '0' <= ch <= '9'


def _is_ident_start(ch):
    return ch == '_' or (ch.isascii() and ch.isalpha())


def _is_ident_part(ch):
    return ch == '_' or (ch.isascii() and ch.isalnum())


def _scan_numeral(s, start):
    """Return the end index of the numeral-like run starting at start."""
    n = len(s)
    j = start
    while j < n:
        c = s[j]
        if (c.isascii() and c.isalnum()) or c == '.':
            j += 1
        elif c in '+-' and j > start and s[j - 1] in 'eE':
            j += 1
        else:
            break
    return j


def _convert_numeral(text):
    if not _NUMERAL_RE.fullmatch(text):
        raise SyntaxError(f"'{text}' is not a numeral")
    if '.' in text or 'e' in text or 'E' in text:
        return float(text)
    return int(text)


def _error_at(message, column):
    exc = SyntaxError(message)
    exc.offset = column
    return exc


def _scan(s):
    """Tokenize s. Returns (tokens, starts) where starts holds 1-based columns."""
    tokens = []
    starts = []
    i = 0
    n = len(s)
    while i < n:
        ch = s[i]
        two = s[i:i + 2]
        start = i
        if ch.isspace():
            i += 1
            continue
        if ch in DELIMITERS:
            tokens.append(ch)
            i += 1
        elif _is_digit(ch) or (ch == '.' and i + 1 < n and _is_digit(s[i + 1])):
            end = _scan_numeral(s, i)
            try:
                value = _convert_numeral(s[i:end])
            except SyntaxError as exc:
                raise _error_at(exc.msg, start + 1)
            tokens.append(value)
            i = end
        elif ch in '+-' and i + 1 < n and (
            _is_digit(s[i + 1])
            or (s[i + 1] == '.' and i + 2 < n and _is_digit(s[i + 2]))
        ):
            end = _scan_numeral(s, i + 1)
            try:
                value = _convert_numeral(s[i:end])
            except SyntaxError as exc:
                raise _error_at(exc.msg, start + 1)
            tokens.append(value)
            i = end
        elif two in ('**', '//'):
            tokens.append(two)
            i += 2
        elif ch in '+-*/%':
            tokens.append(ch)
            i += 1
        elif _is_ident_start(ch):
            end = i + 1
            while end < n and _is_ident_part(s[end]):
                end += 1
            tokens.append(s[i:end])
            i = end
        else:
            raise _error_at(f"'{ch}' is not a token", start + 1)
        starts.append(start + 1)
    return tokens, starts


def tokenize(s):
    """Split source text into tokens.

    Numerals become Python numbers; every other token becomes a str.
    Whitespace is skipped.
    """
    tokens, _ = _scan(s)
    return tokens


def next_token(src: Buffer):
    """Consume and return the next token from the buffer."""
    if not src.has_more():
        raise SyntaxError("Incomplete expression")
    return src.pop()


# ---------------------------------------------------------------------------
# Parser helpers
# ---------------------------------------------------------------------------

def _peek(src):
    if not src.has_more():
        raise SyntaxError("Incomplete expression")
    return src.current()


def _is_numeral(tok):
    return isinstance(tok, (int, float)) and not isinstance(tok, bool)


def _is_identifier(tok):
    return (
        isinstance(tok, str)
        and len(tok) > 0
        and _is_ident_start(tok[0])
        and tok not in KEYWORDS
    )


def _is_name_ref(tok):
    return _is_identifier(tok) or (isinstance(tok, str) and tok in OPERATORS)


def _unexpected(tok):
    return SyntaxError(f"Unexpected token '{tok}'")


def _expect(src, expected):
    tok = _peek(src)
    if not (isinstance(tok, str) and tok == expected):
        raise _unexpected(tok)
    next_token(src)


def _parse_params(src):
    params = []
    tok = _peek(src)
    if not _is_identifier(tok):
        return params
    params.append(next_token(src))
    while src.has_more() and isinstance(src.current(), str) and src.current() == ',':
        next_token(src)
        tok = _peek(src)
        if not _is_identifier(tok):
            raise _unexpected(tok)
        name = next_token(src)
        if name in params:
            raise SyntaxError(f"Duplicate parameter '{name}'")
        params.append(name)
    return params


def _parse_args(src):
    """Parse call arguments; the opening parenthesis has already been consumed."""
    args = []
    tok = _peek(src)
    if isinstance(tok, str) and tok == ')':
        next_token(src)
        return args
    while True:
        args.append(_parse_expr(src))
        tok = _peek(src)
        if isinstance(tok, str) and tok == ',':
            next_token(src)
            continue
        if isinstance(tok, str) and tok == ')':
            next_token(src)
            return args
        raise _unexpected(tok)


def _parse_primary(src):
    tok = _peek(src)
    if _is_numeral(tok):
        next_token(src)
        return Literal(tok)
    if _is_name_ref(tok):
        next_token(src)
        return Name(tok)
    if isinstance(tok, str) and tok == '(':
        next_token(src)
        expr = _parse_expr(src)
        _expect(src, ')')
        return expr
    raise _unexpected(tok)


def _parse_postfix(src):
    expr = _parse_primary(src)
    while src.has_more():
        tok = src.current()
        if isinstance(tok, str) and tok == '(':
            next_token(src)
            args = _parse_args(src)
            expr = CallExpr(expr, args)
        else:
            break
    return expr


def _parse_expr(src):
    tok = _peek(src)
    if isinstance(tok, str) and tok == 'lambda':
        next_token(src)
        params = _parse_params(src)
        _expect(src, ':')
        body = _parse_expr(src)
        return LambdaExpr(params, body)
    return _parse_postfix(src)


def read(s: str):
    """Tokenize the string and parse exactly one expression from it.

    Raised SyntaxError objects carry the 1-based column of the problem in
    their ``offset`` attribute.
    """
    tokens, starts = _scan(s)
    total = len(tokens)
    src = Buffer(tokens)
    try:
        if not src.has_more():
            raise SyntaxError("Incomplete expression")
        expr = _parse_expr(src)
        if src.has_more():
            raise _unexpected(src.current())
        return expr
    except SyntaxError as exc:
        index = total - len(src)
        if index < total:
            column = starts[index]
        else:
            column = len(s) + 1
        if getattr(exc, "offset", None) is None:
            exc.offset = column
        raise
