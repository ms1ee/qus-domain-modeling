"""Lexical analysis (tokenize) and syntax analysis (parse) for PyCombinator.

Grammar:
    expr      := primary postfix*
    primary   := NUMBER | NAME | '(' expr ')' | lambda
    postfix   := '(' [expr (',' expr)*] ')'
    lambda    := 'lambda' [NAME (',' NAME)*] ':' expr
"""

import re

from src.buffer import Buffer
from src.expr import CallExpr, LambdaExpr, Literal, Name

DELIMITERS = ('(', ')', ',', ':')
KEYWORDS = ('lambda',)

_NUMERAL_RE = re.compile(r'-?\d+(\.\d+)?')


def _is_ident_start(c: str) -> bool:
    return c == '_' or ('a' <= c <= 'z') or ('A' <= c <= 'Z')


def _is_ident_part(c: str) -> bool:
    return _is_ident_start(c) or ('0' <= c <= '9')


def next_token(src: Buffer):
    """Read the next token from a character buffer.

    Returns a Python number for numerals, a str for every other token,
    or None when the input is exhausted.
    """
    while src.has_more() and src.current().isspace():
        src.pop()
    if not src.has_more():
        return None

    c = src.current()

    if c in DELIMITERS:
        src.pop()
        return c

    if _is_ident_start(c):
        chars = []
        while src.has_more() and _is_ident_part(src.current()):
            chars.append(src.pop())
        return ''.join(chars)

    if ('0' <= c <= '9') or c == '-':
        chars = []
        while (src.has_more()
               and not src.current().isspace()
               and src.current() not in DELIMITERS):
            chars.append(src.pop())
        text = ''.join(chars)
        if not _NUMERAL_RE.fullmatch(text):
            raise SyntaxError(f"'{text}' is not a numeral")
        if '.' in text:
            return float(text)
        return int(text)

    raise SyntaxError(f"'{c}' is not a token")


def tokenize(s: str) -> list:
    """Convert a string into a list of tokens."""
    src = Buffer(s)
    tokens = []
    while True:
        tok = next_token(src)
        if tok is None:
            break
        tokens.append(tok)
    return tokens


def _is_name_token(tok) -> bool:
    return (isinstance(tok, str)
            and tok not in DELIMITERS
            and tok not in KEYWORDS)


def _is_number_token(tok) -> bool:
    return isinstance(tok, (int, float)) and not isinstance(tok, bool)


def _take(buf: Buffer):
    """Consume the next token, failing if the input is exhausted."""
    if not buf.has_more():
        raise SyntaxError("Incomplete expression")
    return buf.pop()


def _parse_lambda(buf: Buffer) -> LambdaExpr:
    params = []
    if buf.has_more() and buf.current() == ':':
        buf.pop()
    else:
        while True:
            tok = _take(buf)
            if not _is_name_token(tok):
                raise SyntaxError(f"Unexpected token '{tok}' in parameter list")
            if tok in params:
                raise SyntaxError(f"Duplicate parameter '{tok}'")
            params.append(tok)
            tok = _take(buf)
            if tok == ':':
                break
            if tok == ',':
                continue
            raise SyntaxError(f"Unexpected token '{tok}' in parameter list")
    body = _parse_expr(buf)
    return LambdaExpr(params, body)


def _parse_arguments(buf: Buffer) -> list:
    operands = []
    if buf.has_more() and buf.current() == ')':
        buf.pop()
        return operands
    while True:
        operands.append(_parse_expr(buf))
        tok = _take(buf)
        if tok == ')':
            return operands
        if tok == ',':
            continue
        raise SyntaxError(f"Unexpected token '{tok}' in argument list")


def _parse_expr(buf: Buffer):
    tok = _take(buf)
    if tok == 'lambda':
        expr = _parse_lambda(buf)
    elif tok == '(':
        expr = _parse_expr(buf)
        closing = _take(buf)
        if closing != ')':
            raise SyntaxError(f"Expected ')' but got '{closing}'")
    elif _is_name_token(tok):
        expr = Name(tok)
    elif _is_number_token(tok):
        expr = Literal(tok)
    else:
        raise SyntaxError(f"Unexpected token '{tok}'")

    while buf.has_more() and buf.current() == '(':
        buf.pop()
        expr = CallExpr(expr, _parse_arguments(buf))
    return expr


def read(s: str):
    """Tokenize the string and parse exactly one expression from it."""
    buf = Buffer(tokenize(s))
    if not buf.has_more():
        raise SyntaxError("Incomplete expression")
    expr = _parse_expr(buf)
    if buf.has_more():
        raise SyntaxError(f"Unexpected token '{buf.current()}' after expression")
    return expr
