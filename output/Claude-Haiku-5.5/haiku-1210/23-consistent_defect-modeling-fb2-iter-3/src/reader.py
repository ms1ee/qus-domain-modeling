"""Lexer and parser for PyCombinator."""

import re
import string

from src.buffer import Buffer
from src.expr import Literal, Name, CallExpr, LambdaExpr

KEYWORDS = ("lambda", "fn")

_DELIMITERS = "(),:"
_DIGITS = string.digits
_IDENT_START = string.ascii_letters + "_"
_IDENT_CHARS = string.ascii_letters + string.digits + "_"
_NUM_CHARS = string.ascii_letters + string.digits + "._"

_NUMERAL_RE = re.compile(r"-?[0-9]+(\.[0-9]+)?")
_IDENT_RE = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")


def tokenize(s):
    """Split source text into tokens.

    Numerals become Python int/float values; every other token is a str.
    """
    tokens = []
    i = 0
    n = len(s)
    while i < n:
        c = s[i]
        if c.isspace():
            i += 1
        elif c in _DELIMITERS:
            tokens.append(c)
            i += 1
        elif c in _DIGITS or (c == "-" and i + 1 < n and s[i + 1] in _DIGITS):
            start = i
            i += 1
            while i < n and s[i] in _NUM_CHARS:
                i += 1
            text = s[start:i]
            if not _NUMERAL_RE.fullmatch(text):
                raise SyntaxError(f"'{text}' is not a numeral")
            tokens.append(float(text) if "." in text else int(text))
        elif c in _IDENT_START:
            start = i
            i += 1
            while i < n and s[i] in _IDENT_CHARS:
                i += 1
            tokens.append(s[start:i])
        else:
            raise SyntaxError(f"'{c}' is not a token")
    return tokens


def _is_number(token):
    return isinstance(token, (int, float))


def _is_identifier(token):
    return (
        isinstance(token, str)
        and _IDENT_RE.fullmatch(token) is not None
        and token not in KEYWORDS
    )


def _unexpected(token):
    return SyntaxError(f"Unexpected token '{token}'")


def _parse_lambda(src):
    """Parse the rest of a lambda expression after its keyword."""
    parameters = []
    if src.current() == ":":
        src.pop()
    else:
        while True:
            token = src.pop()
            if not _is_identifier(token):
                raise SyntaxError(f"Unexpected token '{token}' in parameter list")
            if token in parameters:
                raise SyntaxError(f"Duplicate parameter '{token}'")
            parameters.append(token)
            separator = src.pop()
            if separator == ":":
                break
            if separator != ",":
                raise SyntaxError(f"Unexpected token '{separator}' in parameter list")
    body = next_token(src)
    return LambdaExpr(parameters, body)


def _parse_primary(src):
    token = src.pop()
    if _is_number(token):
        return Literal(token)
    if token == "(":
        expr = next_token(src)
        closing = src.pop()
        if closing != ")":
            raise SyntaxError(f"Unexpected token '{closing}', expected ')'")
        return expr
    if isinstance(token, str) and token in KEYWORDS:
        return _parse_lambda(src)
    if _is_identifier(token):
        return Name(token)
    raise _unexpected(token)


def _parse_operands(src):
    """Parse call arguments; the opening '(' has already been consumed."""
    operands = []
    if src.current() == ")":
        src.pop()
        return operands
    while True:
        operands.append(next_token(src))
        token = src.pop()
        if token == ")":
            return operands
        if token != ",":
            raise _unexpected(token)


def next_token(src: Buffer):
    """Parse one expression starting at the next token of src.

    An expression is a primary (literal, name, parenthesized expression, or
    lambda) followed by zero or more call suffixes.
    """
    expr = _parse_primary(src)
    while src.current() == "(":
        src.pop()
        operands = _parse_operands(src)
        expr = CallExpr(expr, operands)
    return expr


def read(s: str):
    """Tokenize the string and parse exactly one expression from it."""
    buffer = Buffer(tokenize(s))
    expr = next_token(buffer)
    if buffer.has_more():
        raise _unexpected(buffer.current())
    return expr
