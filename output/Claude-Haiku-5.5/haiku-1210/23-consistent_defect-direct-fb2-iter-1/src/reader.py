"""Lexical analysis and syntactic analysis (parsing)."""

import re
import string

from src.buffer import Buffer
from src.expr import Literal, Name, CallExpr, LambdaExpr

_DELIMITERS = "(),:"
_NAME_START = string.ascii_letters + "_"
_NAME_CHARS = string.ascii_letters + string.digits + "_"
_DIGITS = string.digits
_KEYWORDS = {"lambda"}
_NUMERAL_RE = re.compile(r"-?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)")


# ---------------------------------------------------------------------------
# Lexer
# ---------------------------------------------------------------------------

def _starts_numeral(s, i):
    c = s[i]
    if c in _DIGITS:
        return True
    if c == "-" or c == ".":
        return i + 1 < len(s) and s[i + 1] in _DIGITS
    return False


def _to_number(text):
    if "." in text:
        return float(text)
    return int(text)


def tokenize(s):
    """Convert a string into a list of tokens.

    Numeral tokens are Python numbers; every other token is a str.
    """
    tokens = []
    i, n = 0, len(s)
    while i < n:
        c = s[i]
        if c.isspace():
            i += 1
        elif c in _DELIMITERS:
            tokens.append(c)
            i += 1
        elif c in _NAME_START:
            j = i + 1
            while j < n and s[j] in _NAME_CHARS:
                j += 1
            tokens.append(s[i:j])
            i = j
        elif _starts_numeral(s, i):
            j = i + 1
            while j < n and (s[j] in _NAME_CHARS or s[j] == "."):
                j += 1
            text = s[i:j]
            if not _NUMERAL_RE.fullmatch(text):
                raise SyntaxError(f"'{text}' is not a numeral")
            tokens.append(_to_number(text))
            i = j
        else:
            raise SyntaxError(f"'{c}' is not a token")
    return tokens


# ---------------------------------------------------------------------------
# Parser
# ---------------------------------------------------------------------------

def next_token(src):
    """Consume and return the next token of the Buffer src.

    Raises SyntaxError("Incomplete expression") if no tokens remain.
    """
    return src.pop()


def _is_number(token):
    return isinstance(token, (int, float)) and not isinstance(token, bool)


def _is_name(token):
    return (
        isinstance(token, str)
        and len(token) > 0
        and token[0] in _NAME_START
        and token not in _KEYWORDS
    )


def _expect(src, expected):
    token = next_token(src)
    if token != expected:
        raise SyntaxError(f"Unexpected token '{token}', expected '{expected}'")


def _read_expr(src):
    """expr := primary ( '(' [expr (',' expr)*] ')' )*"""
    expr = _read_primary(src)
    while src.current() == "(":
        next_token(src)
        operands = _read_operands(src)
        expr = CallExpr(expr, operands)
    return expr


def _read_primary(src):
    token = next_token(src)
    if _is_number(token):
        return Literal(token)
    if token == "(":
        expr = _read_expr(src)
        _expect(src, ")")
        return expr
    if token == "lambda":
        return _read_lambda(src)
    if _is_name(token):
        return Name(token)
    raise SyntaxError(f"Unexpected token '{token}'")


def _read_operands(src):
    """Read call operands after '(' up to and including ')'."""
    operands = []
    if src.current() == ")":
        next_token(src)
        return operands
    while True:
        operands.append(_read_expr(src))
        token = next_token(src)
        if token == ")":
            return operands
        if token != ",":
            raise SyntaxError(f"Unexpected token '{token}', expected ',' or ')'")


def _read_lambda(src):
    """Read 'lambda [params]: body' after the keyword has been consumed."""
    parameters = []
    if src.current() == ":":
        next_token(src)
    else:
        while True:
            token = next_token(src)
            if not _is_name(token):
                raise SyntaxError(f"Unexpected token '{token}', expected a parameter name")
            parameters.append(token)
            token = next_token(src)
            if token == ":":
                break
            if token != ",":
                raise SyntaxError(f"Unexpected token '{token}', expected ',' or ':'")
    body = _read_expr(src)
    return LambdaExpr(parameters, body)


def read(s):
    """Tokenize the string s and parse exactly one expression from it."""
    src = Buffer(tokenize(s))
    expr = _read_expr(src)
    if src.has_more():
        raise SyntaxError(f"Unexpected token '{src.current()}' after expression")
    return expr
