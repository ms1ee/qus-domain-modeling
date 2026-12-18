"""Lexical analysis (tokenize) and syntax analysis (parsing) for PyCombinator."""

import re

from src.buffer import Buffer
from src.expr import Literal, Name, CallExpr, LambdaExpr

DELIMITERS = ('(', ')', ',', ':')
KEYWORDS = ('lambda',)

_INT_RE = re.compile(r'-?[0-9]+')
_FLOAT_RE = re.compile(r'-?[0-9]+\.[0-9]+')


def _parse_numeral(text):
    """Convert numeral text to a Python number, or raise SyntaxError."""
    if _INT_RE.fullmatch(text):
        return int(text)
    if _FLOAT_RE.fullmatch(text):
        return float(text)
    raise SyntaxError(f"'{text}' is not a numeral")


def _is_word_char(c):
    return c.isalnum() or c == '_'


def tokenize(s):
    """Split a string into tokens.

    Numeral tokens are returned as Python numbers (int or float); every
    other token is returned as a str.
    """
    tokens = []
    i = 0
    n = len(s)
    while i < n:
        c = s[i]
        if c.isspace():
            i += 1
            continue
        if c in DELIMITERS:
            tokens.append(c)
            i += 1
            continue
        if ('0' <= c <= '9') or (c == '-' and i + 1 < n and '0' <= s[i + 1] <= '9'):
            j = i + 1
            while j < n and (_is_word_char(s[j]) or s[j] == '.'):
                j += 1
            tokens.append(_parse_numeral(s[i:j]))
            i = j
            continue
        if c.isalpha() or c == '_':
            j = i + 1
            while j < n and _is_word_char(s[j]):
                j += 1
            tokens.append(s[i:j])
            i = j
            continue
        raise SyntaxError(f"'{c}' is not a token")
    return tokens


def next_token(src: Buffer):
    """Consume and return the next token of the buffer."""
    if not src.has_more():
        raise SyntaxError("Incomplete expression")
    return src.pop()


def _is_number(tok):
    return isinstance(tok, (int, float)) and not isinstance(tok, bool)


def _is_name(tok):
    return isinstance(tok, str) and tok not in DELIMITERS and tok not in KEYWORDS


def _expect(src, expected):
    tok = next_token(src)
    if tok != expected:
        raise SyntaxError(f"Unexpected token '{tok}'")


def _read_operands(src):
    """Read call operands; the opening '(' has already been consumed."""
    operands = []
    if src.has_more() and src.current() == ')':
        src.pop()
        return operands
    while True:
        operands.append(_read_expr(src))
        tok = next_token(src)
        if tok == ')':
            return operands
        if tok == ',':
            continue
        raise SyntaxError(f"Unexpected token '{tok}'")


def _read_lambda(src):
    """Read a lambda expression; the 'lambda' keyword has already been consumed."""
    params = []
    tok = next_token(src)
    if tok == ':':
        return LambdaExpr(params, _read_expr(src))
    while True:
        if not _is_name(tok):
            raise SyntaxError(f"Unexpected token '{tok}'")
        params.append(tok)
        tok = next_token(src)
        if tok == ':':
            break
        if tok == ',':
            tok = next_token(src)
            continue
        raise SyntaxError(f"Unexpected token '{tok}'")
    body = _read_expr(src)
    return LambdaExpr(params, body)


def _read_expr(src):
    tok = next_token(src)
    if _is_number(tok):
        expr = Literal(tok)
    elif tok == '(':
        expr = _read_expr(src)
        _expect(src, ')')
    elif tok == 'lambda':
        expr = _read_lambda(src)
    elif _is_name(tok):
        expr = Name(tok)
    else:
        raise SyntaxError(f"Unexpected token '{tok}'")

    while src.has_more() and src.current() == '(':
        src.pop()
        operands = _read_operands(src)
        expr = CallExpr(expr, operands)
    return expr


def read(s: str):
    """Tokenize the string and parse exactly one expression from it."""
    src = Buffer(tokenize(s))
    if not src.has_more():
        raise SyntaxError("Incomplete expression")
    expr = _read_expr(src)
    if src.has_more():
        raise SyntaxError(f"Unexpected token '{src.current()}'")
    return expr
