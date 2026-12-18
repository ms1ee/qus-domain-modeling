"""Lexical analysis (tokenize) and syntax analysis (read) for PyCombinator."""

import re

from src.buffer import Buffer
from src.expr import Literal, Name, CallExpr, LambdaExpr

DELIMITERS = ('(', ')', ',', ':')
KEYWORDS = ('lambda',)


def _is_digit(c):
    return '0' <= c <= '9'


def _is_letter(c):
    return ('a' <= c <= 'z') or ('A' <= c <= 'Z')


def _is_ident_start(c):
    return _is_letter(c) or c == '_'


def _is_ident_char(c):
    return _is_ident_start(c) or _is_digit(c)


def _parse_numeral(text):
    """Convert numeral text (optionally signed) to a Python int or float."""
    if re.fullmatch(r'-?[0-9]+', text):
        return int(text)
    if re.fullmatch(r'-?[0-9]+\.[0-9]+', text):
        return float(text)
    raise SyntaxError(f"'{text}' is not a numeral")


def tokenize(s):
    """Split the string into tokens.

    Numeral tokens are returned as Python numbers; every other token is a str.
    """
    tokens = []
    i = 0
    n = len(s)
    while i < n:
        c = s[i]
        if c.isspace():
            i += 1
        elif c in DELIMITERS:
            tokens.append(c)
            i += 1
        elif _is_digit(c) or (c == '-' and i + 1 < n and _is_digit(s[i + 1])):
            j = i + 1
            while j < n and (_is_ident_char(s[j]) or s[j] == '.'):
                j += 1
            tokens.append(_parse_numeral(s[i:j]))
            i = j
        elif _is_ident_start(c):
            j = i
            while j < n and _is_ident_char(s[j]):
                j += 1
            tokens.append(s[i:j])
            i = j
        else:
            raise SyntaxError(f"'{c}' is not a token")
    return tokens


def next_token(src: Buffer):
    """Consume and return the next token; raise if the input has ended."""
    token = src.pop()
    if token is None:
        raise SyntaxError("Incomplete expression")
    return token


def _is_identifier(tok):
    return isinstance(tok, str) and tok not in DELIMITERS and tok not in KEYWORDS


def read(s: str):
    """Tokenize the string and parse exactly one expression from it."""
    src = Buffer(tokenize(s))
    expr = _read_expr(src)
    if src.has_more():
        raise SyntaxError(f"Unexpected token '{src.current()}'")
    return expr


def _read_expr(src):
    tok = next_token(src)
    if not isinstance(tok, str):
        expr = Literal(tok)
    elif tok == '(':
        expr = _read_expr(src)
        closing = next_token(src)
        if closing != ')':
            raise SyntaxError(f"Expected ')' but found '{closing}'")
    elif tok == 'lambda':
        expr = _read_lambda(src)
    elif tok in DELIMITERS:
        raise SyntaxError(f"Unexpected token '{tok}'")
    else:
        expr = Name(tok)

    # Call expressions: primary followed by one or more argument lists.
    while src.current() == '(':
        src.pop()
        operands = _read_operands(src)
        expr = CallExpr(expr, operands)
    return expr


def _read_lambda(src):
    params = []
    if src.current() == ':':
        src.pop()
    else:
        while True:
            tok = next_token(src)
            if not _is_identifier(tok):
                raise SyntaxError(f"'{tok}' is not a parameter name")
            params.append(tok)
            sep = next_token(src)
            if sep == ':':
                break
            if sep != ',':
                raise SyntaxError(f"Expected ',' or ':' but found '{sep}'")
    body = _read_expr(src)
    return LambdaExpr(params, body)


def _read_operands(src):
    operands = []
    if src.current() == ')':
        src.pop()
        return operands
    while True:
        operands.append(_read_expr(src))
        tok = next_token(src)
        if tok == ')':
            return operands
        if tok != ',':
            raise SyntaxError(f"Expected ',' or ')' but found '{tok}'")
