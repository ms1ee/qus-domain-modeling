"""Lexical analysis (tokenize) and syntax analysis (parse) of PyCombinator code.

Grammar:
    expr      := 'lambda' [params] ':' expr | call
    params    := NAME (',' NAME)*
    call      := primary ( '(' [expr (',' expr)*] ')' )*
    primary   := NUMBER | NAME | '(' expr ')'
"""

import re
import string

from src.buffer import Buffer
from src.expr import Literal, Name, CallExpr, LambdaExpr

DELIMITERS = ('(', ')', ',', ':')
KEYWORDS = ('lambda',)

_DIGITS = '0123456789'
_NAME_START = string.ascii_letters + '_'
_NAME_CHARS = _NAME_START + _DIGITS
_NUMERAL_RE = re.compile(r'[0-9]+\.?[0-9]*|\.[0-9]+')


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
        if c in ' \t\r\n\f\v':
            i += 1
            continue
        if c in DELIMITERS:
            tokens.append(c)
            i += 1
            continue
        if c in _DIGITS or (c == '.' and i + 1 < n and s[i + 1] in _DIGITS):
            j = i
            while j < n and (s[j] in _NAME_CHARS or s[j] == '.'):
                j += 1
            tokens.append(_parse_numeral(s[i:j]))
            i = j
            continue
        if c in _NAME_START:
            j = i
            while j < n and s[j] in _NAME_CHARS:
                j += 1
            tokens.append(s[i:j])
            i = j
            continue
        raise SyntaxError(f"'{c}' is not a token")
    return tokens


def next_token(src: Buffer):
    """Consume and return the next token from the buffer."""
    if src.is_empty():
        raise SyntaxError("Incomplete expression")
    return src.pop()


def _is_name(tok):
    return isinstance(tok, str) and tok not in DELIMITERS and tok not in KEYWORDS


def _is_number(tok):
    return isinstance(tok, (int, float)) and not isinstance(tok, bool)


def _read_primary(src: Buffer):
    tok = next_token(src)
    if _is_number(tok):
        return Literal(tok)
    if tok == '(':
        expr = _read_expr(src)
        closing = next_token(src)
        if closing != ')':
            raise SyntaxError(f"Expected ')' but got '{closing}'")
        return expr
    if _is_name(tok):
        return Name(tok)
    raise SyntaxError(f"Unexpected token '{tok}'")


def _read_call(src: Buffer):
    expr = _read_primary(src)
    while src.current() == '(':
        next_token(src)  # consume '('
        operands = []
        if src.current() == ')':
            next_token(src)
        else:
            while True:
                operands.append(_read_expr(src))
                tok = next_token(src)
                if tok == ')':
                    break
                if tok != ',':
                    raise SyntaxError(f"Expected ',' or ')' but got '{tok}'")
        expr = CallExpr(expr, operands)
    return expr


def _read_lambda(src: Buffer):
    next_token(src)  # consume 'lambda'
    params = []
    if src.current() != ':':
        while True:
            tok = next_token(src)
            if not _is_name(tok):
                raise SyntaxError(f"'{tok}' is not a valid parameter name")
            if tok in params:
                raise SyntaxError(f"Duplicate parameter '{tok}'")
            params.append(tok)
            if src.current() == ',':
                next_token(src)
                continue
            break
    colon = next_token(src)
    if colon != ':':
        raise SyntaxError(f"Expected ':' after lambda parameters but got '{colon}'")
    body = _read_expr(src)
    return LambdaExpr(params, body)


def _read_expr(src: Buffer):
    if src.current() == 'lambda':
        return _read_lambda(src)
    return _read_call(src)


def read(s: str):
    """Tokenize the string and parse exactly one expression from it."""
    src = Buffer(tokenize(s))
    if src.is_empty():
        raise SyntaxError("Incomplete expression")
    expr = _read_expr(src)
    if not src.is_empty():
        raise SyntaxError(f"Unexpected token '{src.current()}'")
    return expr
