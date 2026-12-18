"""Lexical analysis (tokenize) and syntax analysis (parsing) for PyCombinator."""

import re

from src.buffer import Buffer
from src.expr import Literal, Name, CallExpr, LambdaExpr

DELIMITERS = ("(", ")", ",", ":")
KEYWORDS = ("lambda",)

_DIGITS = "0123456789"
_LETTERS = "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ_"
_INT_RE = re.compile(r"[+-]?[0-9]+")
_FLOAT_RE = re.compile(
    r"[+-]?(?:[0-9]+\.[0-9]*|\.[0-9]+)(?:[eE][+-]?[0-9]+)?|[+-]?[0-9]+[eE][+-]?[0-9]+"
)
_EXP_PREFIX_RE = re.compile(r"[+-]?[0-9]*\.?[0-9]*[eE]")
_IDENT_RE = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")


def _syntax_error(message, position=None):
    """Build a SyntaxError carrying a 1-based column offset when known."""
    err = SyntaxError(message)
    if position is not None:
        err.offset = position + 1
    return err


def _parse_numeral(text, position):
    """Convert numeral text to an int or float, or raise SyntaxError."""
    if _INT_RE.fullmatch(text):
        return int(text)
    if _FLOAT_RE.fullmatch(text):
        return float(text)
    raise _syntax_error(f"'{text}' is not a numeral", position)


def _starts_numeral(s, i):
    """Return True if a numeral (optionally signed) starts at index i."""
    n = len(s)
    c = s[i]
    if c in "+-":
        i += 1
        if i >= n:
            return False
        c = s[i]
    if c in _DIGITS:
        return True
    return c == "." and i + 1 < n and s[i + 1] in _DIGITS


def tokenize(s):
    """Split a string into tokens.

    Numeral tokens are returned as Python int/float; every other token is a str.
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
        elif _starts_numeral(s, i):
            j = i
            if s[j] in "+-":
                j += 1
            while j < n:
                ch = s[j]
                if ch in _DIGITS or ch in _LETTERS or ch == ".":
                    j += 1
                elif (
                    ch in "+-"
                    and s[j - 1] in "eE"
                    and _EXP_PREFIX_RE.fullmatch(s[i:j])
                ):
                    j += 1
                else:
                    break
            tokens.append(_parse_numeral(s[i:j], i))
            i = j
        elif c in _LETTERS:
            j = i
            while j < n and (s[j] in _DIGITS or s[j] in _LETTERS):
                j += 1
            tokens.append(s[i:j])
            i = j
        else:
            raise _syntax_error(f"'{c}' is not a token", i)
    return tokens


def _is_number(token):
    return isinstance(token, (int, float)) and not isinstance(token, bool)


def _is_identifier(token):
    return (
        isinstance(token, str)
        and _IDENT_RE.fullmatch(token) is not None
        and token not in KEYWORDS
    )


def _expect(src, expected):
    token = src.current()
    if token is None:
        raise SyntaxError("Incomplete expression")
    if token != expected:
        raise SyntaxError(f"Expected '{expected}' but got '{token}'")
    src.pop()


def _parse_lambda(src):
    src.pop()  # consume 'lambda'
    parameters = []
    if src.current() != ":":
        while True:
            token = src.pop()
            if not _is_identifier(token):
                raise SyntaxError(f"'{token}' is not a valid parameter name")
            parameters.append(token)
            if src.current() == ",":
                src.pop()
                continue
            break
    _expect(src, ":")
    body = next_token(src)
    return LambdaExpr(parameters, body)


def _parse_call(src, operator):
    src.pop()  # consume '('
    operands = []
    if src.current() == ")":
        src.pop()
        return CallExpr(operator, operands)
    while True:
        operands.append(next_token(src))
        token = src.current()
        if token == ",":
            src.pop()
            continue
        if token == ")":
            src.pop()
            break
        if token is None:
            raise SyntaxError("Incomplete expression")
        raise SyntaxError(f"Unexpected token '{token}'")
    return CallExpr(operator, operands)


def next_token(src):
    """Parse one expression starting at the buffer's current position."""
    token = src.current()
    if token is None:
        raise SyntaxError("Incomplete expression")
    if _is_number(token):
        src.pop()
        expr = Literal(token)
    elif token == "lambda":
        expr = _parse_lambda(src)
    elif token == "(":
        src.pop()
        expr = next_token(src)
        _expect(src, ")")
    elif _is_identifier(token):
        src.pop()
        expr = Name(token)
    else:
        raise SyntaxError(f"Unexpected token '{token}'")
    while src.current() == "(":
        expr = _parse_call(src, expr)
    return expr


def read(s):
    """Tokenize the string and parse exactly one expression from it."""
    src = Buffer(tokenize(s))
    expr = next_token(src)
    if src.has_more():
        raise SyntaxError(f"Unexpected token '{src.current()}'")
    return expr
