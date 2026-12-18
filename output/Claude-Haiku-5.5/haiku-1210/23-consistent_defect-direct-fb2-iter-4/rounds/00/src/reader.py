"""Lexical analysis (tokenize) and syntax analysis (parse) for PyCombinator."""

import re

from src.buffer import Buffer
from src.expr import CallExpr, LambdaExpr, Literal, Name

DELIMITERS = ('(', ')', ',', ':')
KEYWORDS = ('lambda',)

_NUMERAL_RE = re.compile(r'-?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)')


def _is_digit(c):
    return '0' <= c <= '9'


def _is_ident_start(c):
    return c == '_' or ('a' <= c <= 'z') or ('A' <= c <= 'Z')


def _is_ident_part(c):
    return _is_ident_start(c) or _is_digit(c)


def _is_numeral_char(c):
    return _is_ident_part(c) or c == '.'


def tokenize(s):
    """Split a string into tokens.

    Numerals become Python int/float values; every other token is a str.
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
        if _is_ident_start(c):
            j = i + 1
            while j < n and _is_ident_part(s[j]):
                j += 1
            tokens.append(s[i:j])
            i = j
            continue
        starts_numeral = (
            _is_digit(c)
            or (c == '-' and i + 1 < n and (_is_digit(s[i + 1]) or s[i + 1] == '.'))
            or (c == '.' and i + 1 < n and _is_digit(s[i + 1]))
        )
        if starts_numeral:
            j = i
            if s[j] == '-':
                j += 1
            while j < n and _is_numeral_char(s[j]):
                j += 1
            text = s[i:j]
            if not _NUMERAL_RE.fullmatch(text):
                raise SyntaxError(f"'{text}' is not a numeral")
            if '.' in text:
                tokens.append(float(text))
            else:
                tokens.append(int(text))
            i = j
            continue
        raise SyntaxError(f"'{c}' is not a token")
    return tokens


def next_token(src: Buffer):
    """Consume and return the next token from the buffer."""
    if src.current() is None:
        raise SyntaxError("Incomplete expression")
    return src.pop()


def _is_numeral(tok):
    return isinstance(tok, (int, float))


def _is_name(tok):
    return (
        isinstance(tok, str)
        and len(tok) > 0
        and _is_ident_start(tok[0])
        and tok not in KEYWORDS
    )


def _expect(src, delimiter):
    tok = src.current()
    if tok is None:
        raise SyntaxError("Incomplete expression")
    if tok != delimiter:
        raise SyntaxError(f"Expected '{delimiter}' but found '{tok}'")
    src.pop()


def _parse_operands(src):
    operands = []
    if src.current() == ')':
        return operands
    while True:
        operands.append(_parse_expr(src))
        if src.current() == ',':
            next_token(src)
            continue
        break
    return operands


def _parse_lambda(src):
    next_token(src)  # consume 'lambda'
    parameters = []
    if src.current() != ':':
        while True:
            tok = src.current()
            if tok is None:
                raise SyntaxError("Incomplete expression")
            if not _is_name(tok):
                raise SyntaxError(f"Unexpected token '{tok}' in parameter list")
            parameters.append(next_token(src))
            if src.current() == ',':
                next_token(src)
                continue
            break
    _expect(src, ':')
    body = _parse_expr(src)
    return LambdaExpr(parameters, body)


def _parse_expr(src):
    tok = src.current()
    if tok is None:
        raise SyntaxError("Incomplete expression")
    if tok == 'lambda':
        return _parse_lambda(src)
    if _is_numeral(tok):
        expr = Literal(next_token(src))
    elif tok == '(':
        next_token(src)
        expr = _parse_expr(src)
        _expect(src, ')')
    elif _is_name(tok):
        expr = Name(next_token(src))
    else:
        raise SyntaxError(f"Unexpected token '{tok}'")
    while src.current() == '(':
        next_token(src)
        operands = _parse_operands(src)
        _expect(src, ')')
        expr = CallExpr(expr, operands)
    return expr


def read(s: str):
    """Tokenize the string and parse exactly one expression from it."""
    src = Buffer(tokenize(s))
    expr = _parse_expr(src)
    if src.current() is not None:
        raise SyntaxError(f"Unexpected token '{src.current()}'")
    return expr
