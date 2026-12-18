"""Lexical and syntax analysis for PyCombinator."""

import re

from src.buffer import Buffer
from src.expr import Literal, Name, CallExpr, LambdaExpr

DIGITS = "0123456789"
DELIMITERS = ("(", ")", ",", ":")
KEYWORDS = ("lambda",)

_INT_RE = re.compile(r"-?[0-9]+")
_FLOAT_RE = re.compile(r"-?(?:[0-9]+\.[0-9]*|\.[0-9]+)")


def _is_numeral_start(c, s, i):
    return c in DIGITS or c in "-."


def tokenize(s):
    """Split a source string into tokens.

    Numerals become Python int/float objects; every other token is a str.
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
        if _is_numeral_start(c, s, i):
            j = i + 1
            while j < n and (s[j].isalnum() or s[j] == "."):
                j += 1
            run = s[i:j]
            if _INT_RE.fullmatch(run):
                tokens.append(int(run))
            elif _FLOAT_RE.fullmatch(run):
                tokens.append(float(run))
            else:
                raise SyntaxError(f"'{run}' is not a numeral")
            i = j
            continue
        if c.isalpha() or c == "_":
            j = i + 1
            while j < n and (s[j].isalnum() or s[j] == "_"):
                j += 1
            tokens.append(s[i:j])
            i = j
            continue
        raise SyntaxError(f"'{c}' is not a token")
    return tokens


def _is_number(tok):
    return isinstance(tok, (int, float)) and not isinstance(tok, bool)


def _is_identifier(tok):
    return (
        isinstance(tok, str)
        and tok not in DELIMITERS
        and tok not in KEYWORDS
    )


def _expect(src, expected):
    tok = src.pop()
    if tok != expected:
        raise SyntaxError(f"Unexpected token '{tok}'")


def _parse_arguments(src):
    """Parse call arguments; the opening '(' has already been consumed."""
    operands = []
    if src.current() == ")":
        src.pop()
        return operands
    while True:
        operands.append(next_token(src))
        tok = src.pop()
        if tok == ")":
            return operands
        if tok == ",":
            continue
        raise SyntaxError(f"Unexpected token '{tok}'")


def _parse_lambda(src):
    """Parse a lambda expression; the 'lambda' keyword has been consumed."""
    parameters = []
    if src.current() == ":":
        src.pop()
    else:
        while True:
            tok = src.pop()
            if not _is_identifier(tok):
                raise SyntaxError(f"Unexpected token '{tok}'")
            parameters.append(tok)
            tok = src.pop()
            if tok == ":":
                break
            if tok == ",":
                continue
            raise SyntaxError(f"Unexpected token '{tok}'")
    body = next_token(src)
    return LambdaExpr(parameters, body)


def next_token(src: Buffer):
    """Parse one expression from the token buffer and return it."""
    tok = src.pop()

    if tok == "lambda":
        return _parse_lambda(src)

    if _is_number(tok):
        expr = Literal(tok)
    elif tok == "(":
        expr = next_token(src)
        _expect(src, ")")
    elif _is_identifier(tok):
        expr = Name(tok)
    else:
        raise SyntaxError(f"Unexpected token '{tok}'")

    while src.current() == "(":
        src.pop()
        operands = _parse_arguments(src)
        expr = CallExpr(expr, operands)
    return expr


def read(s: str):
    """Tokenize the string and parse exactly one expression from it."""
    buf = Buffer(tokenize(s))
    if not buf.has_more():
        raise SyntaxError("Incomplete expression")
    expr = next_token(buf)
    if buf.has_more():
        raise SyntaxError(f"Unexpected token '{buf.current()}'")
    return expr
