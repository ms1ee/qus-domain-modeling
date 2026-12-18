"""Lexical and syntactic analysis for PyCombinator."""

import re
import string

from src.buffer import Buffer
from src.expr import Literal, Name, CallExpr, LambdaExpr

KEYWORDS = ("lambda",)
DELIMITER_CHARS = "(),:"
WHITESPACE_CHARS = " \t\r\n\f\v"

_IDENT_START = set(string.ascii_letters + "_")
_IDENT_BODY = set(string.ascii_letters + string.digits + "_")
_NUMERAL_START = set(string.digits + ".-")
_NUMERAL_BODY = set(string.ascii_letters + string.digits + ".")

_IDENT_RE = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")
_INT_RE = re.compile(r"-?[0-9]+")
_FLOAT_RE = re.compile(r"-?(?:[0-9]+\.[0-9]*|\.[0-9]+)")


def _parse_numeral(text):
    """Convert numeral text to a Python number, or return None if malformed."""
    if _INT_RE.fullmatch(text):
        return int(text)
    if _FLOAT_RE.fullmatch(text):
        return float(text)
    return None


def tokenize(s):
    """Split a string into tokens.

    Numerals become Python numbers; every other token becomes a str.
    Whitespace is skipped.
    """
    tokens = []
    i = 0
    n = len(s)
    while i < n:
        c = s[i]
        if c in WHITESPACE_CHARS or c.isspace():
            i += 1
        elif c in DELIMITER_CHARS:
            tokens.append(c)
            i += 1
        elif c in _IDENT_START:
            j = i + 1
            while j < n and s[j] in _IDENT_BODY:
                j += 1
            tokens.append(s[i:j])
            i = j
        elif c in _NUMERAL_START:
            j = i + 1
            while j < n and s[j] in _NUMERAL_BODY:
                j += 1
            text = s[i:j]
            value = _parse_numeral(text)
            if value is None:
                raise SyntaxError(f"'{text}' is not a numeral")
            tokens.append(value)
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


def _is_number(token):
    return isinstance(token, (int, float)) and not isinstance(token, bool)


def _is_identifier(token):
    return (isinstance(token, str)
            and _IDENT_RE.fullmatch(token) is not None
            and token not in KEYWORDS)


def _parse_expr(src: Buffer):
    """Parse one expression, including any trailing call suffixes."""
    token = next_token(src)
    if _is_number(token):
        expr = Literal(token)
    elif isinstance(token, str) and token == "lambda":
        expr = _parse_lambda(src)
    elif isinstance(token, str) and token == "(":
        expr = _parse_expr(src)
        closing = next_token(src)
        if not (isinstance(closing, str) and closing == ")"):
            raise SyntaxError(f"Unexpected token '{closing}', expected ')'")
    elif _is_identifier(token):
        expr = Name(token)
    else:
        raise SyntaxError(f"Unexpected token '{token}'")

    while isinstance(src.current(), str) and src.current() == "(":
        src.pop()
        expr = CallExpr(expr, _parse_operands(src))
    return expr


def _parse_operands(src: Buffer):
    """Parse call operands after an opening parenthesis has been consumed."""
    operands = []
    if isinstance(src.current(), str) and src.current() == ")":
        src.pop()
        return operands
    while True:
        operands.append(_parse_expr(src))
        token = next_token(src)
        if isinstance(token, str) and token == ")":
            return operands
        if not (isinstance(token, str) and token == ","):
            raise SyntaxError(f"Unexpected token '{token}', expected ',' or ')'")


def _parse_lambda(src: Buffer):
    """Parse 'lambda [params]: body' after the keyword has been consumed."""
    params = []
    if isinstance(src.current(), str) and src.current() == ":":
        src.pop()
    else:
        while True:
            token = next_token(src)
            if not _is_identifier(token):
                raise SyntaxError(f"'{token}' is not a valid parameter name")
            if token in params:
                raise SyntaxError(f"Duplicate parameter '{token}'")
            params.append(token)
            token = next_token(src)
            if isinstance(token, str) and token == ":":
                break
            if not (isinstance(token, str) and token == ","):
                raise SyntaxError(f"Unexpected token '{token}', expected ',' or ':'")
    body = _parse_expr(src)
    return LambdaExpr(params, body)


def read(s: str):
    """Tokenize the string and parse exactly one expression from it."""
    src = Buffer(tokenize(s))
    expr = _parse_expr(src)
    if len(src) > 0:
        raise SyntaxError(f"Unexpected token '{src.current()}' after expression")
    return expr
