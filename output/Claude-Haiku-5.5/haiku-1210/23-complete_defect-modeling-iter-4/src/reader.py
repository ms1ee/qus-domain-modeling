"""Lexical analysis and syntax analysis for PyCombinator."""

import re

from src.buffer import Buffer
from src.expr import Literal, Name, CallExpr, LambdaExpr

DELIMITERS = ('(', ')', ',', ':')
KEYWORDS = ('lambda',)

_NUMERAL_PATTERN = re.compile(r'[0-9]+\.[0-9]*|\.[0-9]+|[0-9]+')


def _is_ident_start(ch):
    return ch == '_' or ch.isalpha()


def _is_ident_char(ch):
    return ch == '_' or ch.isalnum()


def _is_digit(ch):
    return '0' <= ch <= '9'


def _make_numeral(text):
    """Convert numeral text into a Python int or float, or raise SyntaxError."""
    if _NUMERAL_PATTERN.fullmatch(text):
        if '.' in text:
            return float(text)
        return int(text)
    raise SyntaxError(f"'{text}' is not a numeral")


def tokenize(s):
    """Split source text into tokens.

    Numerals become Python numbers; every other token is a str.
    """
    tokens = []
    i = 0
    n = len(s)
    while i < n:
        ch = s[i]
        if ch.isspace():
            i += 1
        elif ch in DELIMITERS:
            tokens.append(ch)
            i += 1
        elif _is_digit(ch) or ch == '.':
            j = i + 1
            while j < n and (_is_digit(s[j]) or s[j] == '.' or _is_ident_char(s[j])):
                j += 1
            tokens.append(_make_numeral(s[i:j]))
            i = j
        elif _is_ident_start(ch):
            j = i + 1
            while j < n and _is_ident_char(s[j]):
                j += 1
            tokens.append(s[i:j])
            i = j
        else:
            raise SyntaxError(f"'{ch}' is not a token")
    return tokens


def next_token(src):
    """Consume and return the next token from the buffer.

    Raises SyntaxError("Incomplete expression") when no tokens remain.
    """
    tok = src.current()
    if tok is None:
        raise SyntaxError("Incomplete expression")
    src.pop()
    return tok


def _is_name(tok):
    return (isinstance(tok, str)
            and tok not in DELIMITERS
            and tok not in KEYWORDS)


def _expect(src, expected):
    tok = next_token(src)
    if tok != expected:
        raise SyntaxError(f"Expected '{expected}', found '{tok}'")


def _read_operands(src):
    """Read call arguments; the opening '(' has already been consumed."""
    operands = []
    if src.current() == ')':
        next_token(src)
        return operands
    while True:
        operands.append(_read_expr(src))
        tok = next_token(src)
        if tok == ')':
            return operands
        if tok != ',':
            raise SyntaxError(f"Expected ',' or ')', found '{tok}'")


def _read_lambda(src):
    """Read a lambda expression; the 'lambda' keyword has already been consumed."""
    params = []
    if src.current() != ':':
        while True:
            name = next_token(src)
            if not _is_name(name):
                raise SyntaxError(f"Unexpected token: '{name}'")
            params.append(name)
            if src.current() == ',':
                next_token(src)
                continue
            break
    _expect(src, ':')
    body = _read_expr(src)
    return LambdaExpr(params, body)


def _read_primary(src):
    tok = next_token(src)
    if isinstance(tok, (int, float)):
        return Literal(tok)
    if tok == 'lambda':
        return _read_lambda(src)
    if tok == '(':
        expr = _read_expr(src)
        _expect(src, ')')
        return expr
    if tok in DELIMITERS:
        raise SyntaxError(f"Unexpected token: '{tok}'")
    return Name(tok)


def _read_expr(src):
    expr = _read_primary(src)
    while src.current() == '(':
        next_token(src)
        operands = _read_operands(src)
        expr = CallExpr(expr, operands)
    return expr


def read(s):
    """Tokenize the string and parse exactly one expression from it."""
    buf = Buffer(tokenize(s))
    expr = _read_expr(buf)
    if buf.has_more():
        tok = buf.current()
        raise SyntaxError(f"Unexpected token: '{tok}'")
    return expr
