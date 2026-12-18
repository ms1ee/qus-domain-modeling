"""Lexical analysis (tokenize) and syntax analysis (read) for PyCombinator."""

import re

from src.buffer import Buffer
from src.expr import Literal, Name, CallExpr, LambdaExpr

_DELIMITERS = "(),:"
_KEYWORD = "lambda"
_DIGITS = set("0123456789")
_NUMERAL_BODY = set("0123456789.eE") | set(
    "abcdfghijklmnopqrstuvwxyzABCDFGHIJKLMNOPQRSTUVWXYZ"
)
_IDENT_CHARS = set("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_")
_IDENT_START = set("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ_")
_IDENT_RE = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")
_FLOAT_RE = re.compile(r"(?:[0-9]+\.?[0-9]*|\.[0-9]+)(?:[eE][0-9]+)?")


def _parse_numeral(text):
    """Convert numeral text (optionally signed) to int or float, or raise SyntaxError."""
    sign = 1
    body = text
    if body and body[0] in "+-":
        if body[0] == "-":
            sign = -1
        body = body[1:]
    if body and all(ch in _DIGITS for ch in body):
        return sign * int(body)
    if _FLOAT_RE.fullmatch(body):
        return sign * float(body)
    raise SyntaxError(f"'{text}' is not a numeral")


def _starts_numeral(s, k):
    """True if a numeral (without sign) starts at index k of s."""
    n = len(s)
    if k >= n:
        return False
    if s[k] in _DIGITS:
        return True
    return s[k] == "." and k + 1 < n and s[k + 1] in _DIGITS


def tokenize(s):
    """Split a string into tokens.

    Numerals become Python numbers (int or float); every other token is a str.
    """
    tokens = []
    i = 0
    n = len(s)
    while i < n:
        c = s[i]
        if c.isspace():
            i += 1
            continue
        if c in _DELIMITERS:
            tokens.append(c)
            i += 1
            continue
        if c in "+-" and _starts_numeral(s, i + 1):
            j = i + 1
        elif _starts_numeral(s, i):
            j = i
        else:
            j = None
        if j is not None:
            while j < n and s[j] in _NUMERAL_BODY:
                j += 1
            tokens.append(_parse_numeral(s[i:j]))
            i = j
            continue
        if c in _IDENT_START:
            j = i
            while j < n and s[j] in _IDENT_CHARS:
                j += 1
            tokens.append(s[i:j])
            i = j
            continue
        raise SyntaxError(f"'{c}' is not a token")
    return tokens


def next_token(src):
    """Consume and return the next token of the buffer.

    Raises SyntaxError("Incomplete expression") if no tokens remain.
    """
    if not src.has_more():
        raise SyntaxError("Incomplete expression")
    tok = src.current()
    src.advance()
    return tok


def _is_numeral(tok):
    return isinstance(tok, (int, float)) and not isinstance(tok, bool)


def _is_name(tok):
    return isinstance(tok, str) and tok != _KEYWORD and _IDENT_RE.fullmatch(tok) is not None


def _expect(src, expected):
    tok = next_token(src)
    if tok != expected:
        raise SyntaxError(f"Unexpected token '{tok}', expected '{expected}'")


def _parse_expression(src):
    expr = _parse_primary(src)
    while src.current() == "(":
        next_token(src)
        operands = []
        if src.current() != ")":
            operands.append(_parse_expression(src))
            while src.current() == ",":
                next_token(src)
                operands.append(_parse_expression(src))
        _expect(src, ")")
        expr = CallExpr(expr, operands)
    return expr


def _parse_primary(src):
    tok = next_token(src)
    if _is_numeral(tok):
        return Literal(tok)
    if tok == "(":
        expr = _parse_expression(src)
        _expect(src, ")")
        return expr
    if tok == _KEYWORD:
        params = []
        if _is_name(src.current()):
            params.append(next_token(src))
            while src.current() == ",":
                next_token(src)
                name = next_token(src)
                if not _is_name(name):
                    raise SyntaxError(f"Unexpected token '{name}'")
                params.append(name)
        _expect(src, ":")
        body = _parse_expression(src)
        return LambdaExpr(params, body)
    if _is_name(tok):
        return Name(tok)
    raise SyntaxError(f"Unexpected token '{tok}'")


def read(s):
    """Tokenize the string and parse exactly one expression from it."""
    src = Buffer(tokenize(s))
    expr = _parse_expression(src)
    if src.has_more():
        raise SyntaxError(f"Unexpected token '{src.current()}'")
    return expr
