"""Lexical and syntactic analysis for PyCombinator."""

import re

from src.buffer import Buffer
from src.expr import Literal, Name, CallExpr, LambdaExpr

DIGITS = "0123456789"
ALPHA = "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ"
DELIMITERS = "(),:"
KEYWORDS = ("lambda",)

NUMERAL_RE = re.compile(r"-?[0-9]+(\.[0-9]+)?")


def tokenize(s):
    """Convert a string into a list of tokens.

    Numeral tokens are returned as Python numbers (int or float);
    every other token is returned as a str.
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
        if c in DIGITS or (c == '-' and i + 1 < n and s[i + 1] in DIGITS):
            j = i + 1
            while j < n and (s[j] in DIGITS or s[j] in ALPHA or s[j] in "._"):
                j += 1
            text = s[i:j]
            if not NUMERAL_RE.fullmatch(text):
                raise SyntaxError(f"'{text}' is not a numeral")
            if '.' in text:
                tokens.append(float(text))
            else:
                tokens.append(int(text))
            i = j
            continue
        if c in ALPHA or c == '_':
            j = i + 1
            while j < n and (s[j] in DIGITS or s[j] in ALPHA or s[j] == '_'):
                j += 1
            tokens.append(s[i:j])
            i = j
            continue
        raise SyntaxError(f"'{c}' is not a token")
    return tokens


def _is_number(token):
    return isinstance(token, (int, float)) and not isinstance(token, bool)


def _is_name(token):
    return (isinstance(token, str)
            and token not in DELIMITERS
            and token not in KEYWORDS)


def _expect(src, expected):
    token = src.pop()
    if token != expected:
        raise SyntaxError(f"Expected '{expected}' but found '{token}'")


def _read_operands(src):
    """Read call operands; the opening '(' has already been consumed."""
    operands = []
    if src.has_more() and src.current() == ')':
        src.pop()
        return operands
    while True:
        operands.append(next_token(src))
        token = src.pop()
        if token == ')':
            return operands
        if token != ',':
            raise SyntaxError(f"Unexpected token '{token}'")


def _read_lambda(src):
    """Read a lambda expression; the 'lambda' keyword has already been consumed."""
    params = []
    if src.has_more() and src.current() == ':':
        src.pop()
    else:
        while True:
            token = src.pop()
            if not _is_name(token):
                raise SyntaxError(f"'{token}' is not a parameter name")
            params.append(token)
            token = src.pop()
            if token == ':':
                break
            if token != ',':
                raise SyntaxError(f"Unexpected token '{token}'")
    body = next_token(src)
    return LambdaExpr(params, body)


def next_token(src):
    """Parse one expression from the buffer, consuming its tokens."""
    if not src.has_more():
        raise SyntaxError("Incomplete expression")
    token = src.pop()
    if _is_number(token):
        expr = Literal(token)
    elif token == 'lambda':
        expr = _read_lambda(src)
    elif token == '(':
        expr = next_token(src)
        _expect(src, ')')
    elif _is_name(token):
        expr = Name(token)
    else:
        raise SyntaxError(f"Unexpected token '{token}'")

    while src.has_more() and src.current() == '(':
        src.pop()
        operands = _read_operands(src)
        expr = CallExpr(expr, operands)
    return expr


def read(s):
    """Tokenize the string and parse exactly one expression from it."""
    src = Buffer(tokenize(s))
    expr = next_token(src)
    if src.has_more():
        raise SyntaxError(f"Unexpected token '{src.current()}'")
    return expr
