"""Lexical analysis and parsing for PyCombinator."""
import re

from src.buffer import Buffer
from src.expr import CallExpr, LambdaExpr, Literal, Name

_PUNCT = ('(', ')', ',', ':')
_KEYWORDS = ('lambda', 'fn')
_NUMERAL_RE = re.compile(r'-?(?:[0-9]+\.?[0-9]*|\.[0-9]+)')


def _parse_numeral(text):
    """Convert numeral text to a Python int or float."""
    if not _NUMERAL_RE.fullmatch(text):
        raise SyntaxError(f"'{text}' is not a numeral")
    if '.' in text:
        return float(text)
    return int(text)


def tokenize(s):
    """Split source text into tokens.

    Numeral tokens are returned as Python numbers; every other token is a str.
    """
    tokens = []
    i = 0
    n = len(s)
    while i < n:
        c = s[i]
        if c.isspace():
            i += 1
            continue
        if c in _PUNCT:
            tokens.append(c)
            i += 1
            continue
        if '0' <= c <= '9' or c in '-.':
            j = i + 1 if c == '-' else i
            while j < n and ('0' <= s[j] <= '9' or s[j] == '.'):
                j += 1
            tokens.append(_parse_numeral(s[i:j]))
            i = j
            continue
        if c == '_' or (c.isascii() and c.isalpha()):
            j = i
            while j < n and (s[j] == '_' or (s[j].isascii() and s[j].isalnum())):
                j += 1
            tokens.append(s[i:j])
            i = j
            continue
        raise SyntaxError(f"'{c}' is not a token")
    return tokens


def next_token(src: Buffer):
    """Consume and return the next token from the buffer, or None at the end."""
    return src.pop()


def _fail(tok):
    if tok is None:
        raise SyntaxError("Incomplete expression")
    raise SyntaxError(f"Unexpected token '{tok}'")


def _is_name(tok):
    return isinstance(tok, str) and tok not in _PUNCT and tok not in _KEYWORDS


def _parse_expr(buf):
    expr = _parse_primary(buf)
    while buf.current() == '(':
        buf.pop()
        expr = CallExpr(expr, _parse_operands(buf))
    return expr


def _parse_primary(buf):
    tok = next_token(buf)
    if tok is None:
        raise SyntaxError("Incomplete expression")
    if isinstance(tok, (int, float)):
        return Literal(tok)
    if tok == '(':
        inner = _parse_expr(buf)
        closing = next_token(buf)
        if closing != ')':
            _fail(closing)
        return inner
    if isinstance(tok, str) and tok in _KEYWORDS:
        return _parse_lambda(buf)
    if _is_name(tok):
        return Name(tok)
    _fail(tok)


def _parse_lambda(buf):
    params = []
    if buf.current() == ':':
        buf.pop()
    else:
        while True:
            tok = next_token(buf)
            if not _is_name(tok):
                _fail(tok)
            params.append(tok)
            sep = next_token(buf)
            if sep == ':':
                break
            if sep != ',':
                _fail(sep)
    body = _parse_expr(buf)
    return LambdaExpr(params, body)


def _parse_operands(buf):
    operands = []
    if buf.current() == ')':
        buf.pop()
        return operands
    while True:
        operands.append(_parse_expr(buf))
        sep = next_token(buf)
        if sep == ')':
            return operands
        if sep != ',':
            _fail(sep)


def read(s: str):
    """Tokenize the string and parse exactly one expression."""
    buf = Buffer(tokenize(s))
    if not buf.has_more():
        raise SyntaxError("Incomplete expression")
    expr = _parse_expr(buf)
    if buf.has_more():
        _fail(buf.current())
    return expr
