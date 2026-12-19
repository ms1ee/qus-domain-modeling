"""Lexical analysis (tokenize) and syntactic analysis (parsing) of PyCombinator code."""

import re

from src.buffer import Buffer
from src.expr import Literal, Name, CallExpr, LambdaExpr

KEYWORDS = {"lambda"}
DELIMITERS = "(),:"

_NUMERAL_RE = re.compile(r"(?:[0-9]+\.?[0-9]*|\.[0-9]+)(?:[eE][+-]?[0-9]+)?")
_IDENT_START = re.compile(r"[A-Za-z_]")
_IDENT_PART = re.compile(r"[A-Za-z0-9_]")


def _to_number(text):
    if "." in text or "e" in text or "E" in text:
        return float(text)
    return int(text)


def tokenize(s):
    """Split a string into tokens.

    Numerals become Python numbers; every other token is a str.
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
        elif ("0" <= c <= "9") or (c == "." and i + 1 < n and "0" <= s[i + 1] <= "9"):
            j = i
            while j < n:
                ch = s[j]
                if ch.isalnum() or ch in "._":
                    j += 1
                elif ch in "+-" and j > i and s[j - 1] in "eE":
                    j += 1
                else:
                    break
            text = s[i:j]
            if not _NUMERAL_RE.fullmatch(text):
                raise SyntaxError(f"'{text}' is not a numeral")
            tokens.append(_to_number(text))
            i = j
        elif _IDENT_START.match(c):
            j = i + 1
            while j < n and _IDENT_PART.match(s[j]):
                j += 1
            tokens.append(s[i:j])
            i = j
        else:
            raise SyntaxError(f"'{c}' is not a token")
    return tokens


def next_token(src: Buffer):
    """Consume and return the next token of the buffer."""
    tok = src.pop()
    if tok is None:
        raise SyntaxError("Incomplete expression")
    return tok


def _is_number(tok):
    return isinstance(tok, (int, float)) and not isinstance(tok, bool)


def _is_name(tok):
    return isinstance(tok, str) and tok.isidentifier() and tok not in KEYWORDS


def _parse_expression(src: Buffer):
    expr = _parse_primary(src)
    while src.current() == "(":
        next_token(src)
        operands = _parse_operands(src)
        expr = CallExpr(expr, operands)
    return expr


def _parse_operands(src: Buffer):
    operands = []
    if src.current() == ")":
        next_token(src)
        return operands
    while True:
        operands.append(_parse_expression(src))
        tok = next_token(src)
        if tok == ")":
            return operands
        if tok != ",":
            raise SyntaxError(f"Expected ',' or ')' but got '{tok}'")


def _parse_primary(src: Buffer):
    tok = next_token(src)
    if _is_number(tok):
        return Literal(tok)
    if tok == "(":
        expr = _parse_expression(src)
        closing = next_token(src)
        if closing != ")":
            raise SyntaxError(f"Expected ')' but got '{closing}'")
        return expr
    if tok == "lambda":
        return _parse_lambda(src)
    if _is_name(tok):
        return Name(tok)
    raise SyntaxError(f"Unexpected token '{tok}'")


def _parse_lambda(src: Buffer):
    params = []
    tok = next_token(src)
    if tok != ":":
        while True:
            if not _is_name(tok):
                raise SyntaxError(f"Expected parameter name but got '{tok}'")
            if tok in params:
                raise SyntaxError(f"Duplicate parameter '{tok}'")
            params.append(tok)
            tok = next_token(src)
            if tok == ":":
                break
            if tok != ",":
                raise SyntaxError(f"Expected ',' or ':' but got '{tok}'")
            tok = next_token(src)
    body = _parse_expression(src)
    return LambdaExpr(params, body)


def read(s: str):
    """Tokenize the string and parse exactly one expression from it."""
    src = Buffer(tokenize(s))
    expr = _parse_expression(src)
    if src.has_more():
        raise SyntaxError(f"Unexpected token '{src.current()}'")
    return expr
