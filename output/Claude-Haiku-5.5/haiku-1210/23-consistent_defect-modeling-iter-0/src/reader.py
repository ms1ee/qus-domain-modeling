"""Lexical and syntactic analysis for PyCombinator."""

import re

from src.buffer import Buffer
from src.expr import CallExpr, LambdaExpr, Literal, Name

DELIMITERS = ('(', ')', ',', ':')
KEYWORDS = ('lambda', 'fn')
NUMERAL_RE = re.compile(r'-?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)')


def _parse_numeral(text):
    """Convert a numeral lexeme into a Python int or float."""
    if not NUMERAL_RE.fullmatch(text):
        raise SyntaxError(f"'{text}' is not a numeral")
    if '.' in text:
        return float(text)
    return int(text)


def _is_ident_start(c):
    return c == '_' or (c.isascii() and c.isalpha())


def _is_ident_part(c):
    return c == '_' or (c.isascii() and c.isalnum())


def tokenize(s):
    """Split a string into tokens.

    Numerals become Python numbers; every other token becomes a str.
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
        starts_numeral = (
            (c.isascii() and c.isdigit())
            or (c in '-.' and i + 1 < n and (s[i + 1].isdigit() or s[i + 1] == '.'))
        )
        if starts_numeral:
            j = i + 1
            while j < n and (s[j].isalnum() or s[j] == '.'):
                j += 1
            tokens.append(_parse_numeral(s[i:j]))
            i = j
            continue
        if _is_ident_start(c):
            j = i + 1
            while j < n and _is_ident_part(s[j]):
                j += 1
            tokens.append(s[i:j])
            i = j
            continue
        raise SyntaxError(f"'{c}' is not a token")
    return tokens


def next_token(src):
    """Consume and return the next token from the buffer.

    Raises SyntaxError("Incomplete expression") if no tokens remain.
    """
    if src.is_empty():
        raise SyntaxError("Incomplete expression")
    return src.pop()


def _is_param(token):
    return (
        isinstance(token, str)
        and token.isidentifier()
        and token not in KEYWORDS
    )


def _unexpected(token):
    return SyntaxError(f"Unexpected token '{token}'")


def _read_atom(src):
    token = next_token(src)
    if isinstance(token, (int, float)):
        return Literal(token)
    if token == '(':
        expr = _read_expr(src)
        close = next_token(src)
        if close != ')':
            raise _unexpected(close)
        return expr
    if token in KEYWORDS:
        return _read_lambda(src)
    if isinstance(token, str) and token not in DELIMITERS:
        return Name(token)
    raise _unexpected(token)


def _read_lambda(src):
    params = []
    token = next_token(src)
    if token != ':':
        while True:
            if not _is_param(token):
                raise _unexpected(token)
            params.append(token)
            token = next_token(src)
            if token == ':':
                break
            if token != ',':
                raise _unexpected(token)
            token = next_token(src)
    body = _read_expr(src)
    return LambdaExpr(params, body)


def _read_expr(src):
    expr = _read_atom(src)
    while src.current() == '(':
        next_token(src)
        operands = []
        if src.current() == ')':
            next_token(src)
        else:
            while True:
                operands.append(_read_expr(src))
                token = next_token(src)
                if token == ')':
                    break
                if token != ',':
                    raise _unexpected(token)
        expr = CallExpr(expr, operands)
    return expr


def read(s):
    """Tokenize the string and parse exactly one expression from it."""
    src = Buffer(tokenize(s))
    if src.is_empty():
        raise SyntaxError("Incomplete expression")
    expr = _read_expr(src)
    if not src.is_empty():
        raise _unexpected(src.current())
    return expr
