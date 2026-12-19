"""Lexer and parser for PyCombinator."""

import re
import string

from src.buffer import Buffer
from src.expr import Literal, Name, CallExpr, LambdaExpr

WHITESPACE = " \t\r\n\f\v"
DELIMITERS = "(),:"
KEYWORDS = ("lambda",)
SIGNS = "+-"

_ASCII_LETTERS = string.ascii_letters
_ASCII_DIGITS = string.digits
_NUMERAL_RE = re.compile(
    r"[+-]?(?:[0-9]+\.?[0-9]*|\.[0-9]+)(?:[eE][+-]?[0-9]+)?"
)


def _is_digit(c):
    return c is not None and c in _ASCII_DIGITS


def _is_alnum(c):
    return c is not None and (c in _ASCII_LETTERS or c in _ASCII_DIGITS)


def _is_ident_start(c):
    return c is not None and (c in _ASCII_LETTERS or c == "_")


def _is_ident_char(c):
    return _is_alnum(c) or c == "_"


def _numeral_start(src):
    """Return True if the upcoming characters begin a numeral (optionally signed)."""
    c = src.current()
    offset = 0
    if c is not None and c in SIGNS:
        offset = 1
    d = src.peek(offset)
    if _is_digit(d):
        return True
    return d == "." and _is_digit(src.peek(offset + 1))


def next_token(src):
    """Read the next token from a character Buffer.

    Returns a Python number for numerals, a str for every other token,
    or None at the end of input.
    """
    while src.current() is not None and src.current() in WHITESPACE:
        src.pop()
    c = src.current()
    if c is None:
        return None

    if c in DELIMITERS:
        src.pop()
        return c

    if _is_ident_start(c):
        chars = []
        while _is_ident_char(src.current()):
            chars.append(src.pop())
        return "".join(chars)

    if _numeral_start(src):
        chars = []
        while True:
            ch = src.current()
            if ch is None:
                break
            if _is_alnum(ch) or ch == ".":
                chars.append(src.pop())
            elif ch in SIGNS and (not chars or chars[-1] in "eE"):
                if not chars or chars[-1] in "eE":
                    chars.append(src.pop())
                else:
                    break
            else:
                break
        text = "".join(chars)
        if not _NUMERAL_RE.fullmatch(text):
            raise SyntaxError(f"'{text}' is not a numeral")
        if any(ch in text for ch in ".eE"):
            return float(text)
        return int(text)

    raise SyntaxError(f"'{c}' is not a token")


def tokenize(s):
    """Convert a string into a list of tokens."""
    src = Buffer(s)
    tokens = []
    while True:
        token = next_token(src)
        if token is None:
            break
        tokens.append(token)
    return tokens


def _pop_token(src):
    token = src.pop()
    if token is None:
        raise SyntaxError("Incomplete expression")
    return token


def _unexpected(token):
    return SyntaxError(f"Unexpected token '{token}'")


def _expect(src, expected):
    token = _pop_token(src)
    if token != expected:
        raise _unexpected(token)


def _is_name(token):
    return isinstance(token, str) and token not in DELIMITERS and token not in KEYWORDS


def _parse_name(src):
    token = _pop_token(src)
    if not _is_name(token):
        raise _unexpected(token)
    return token


def _parse_expr(src):
    if src.current() == "lambda":
        return _parse_lambda(src)
    return _parse_call(src)


def _parse_lambda(src):
    src.pop()  # 'lambda'
    parameters = []
    if src.current() != ":":
        while True:
            parameters.append(_parse_name(src))
            if src.current() == ",":
                src.pop()
                continue
            break
    _expect(src, ":")
    body = _parse_expr(src)
    return LambdaExpr(parameters, body)


def _parse_call(src):
    expr = _parse_primary(src)
    while src.current() == "(":
        src.pop()
        operands = []
        if src.current() != ")":
            while True:
                operands.append(_parse_expr(src))
                if src.current() == ",":
                    src.pop()
                    continue
                break
        _expect(src, ")")
        expr = CallExpr(expr, operands)
    return expr


def _parse_primary(src):
    token = _pop_token(src)
    if isinstance(token, (int, float)):
        return Literal(token)
    if token == "(":
        expr = _parse_expr(src)
        _expect(src, ")")
        return expr
    if _is_name(token):
        return Name(token)
    raise _unexpected(token)


def read(s):
    """Tokenize the string and parse exactly one expression from it."""
    src = Buffer(tokenize(s))
    expr = _parse_expr(src)
    if src.has_more():
        raise _unexpected(src.current())
    return expr
