"""Lexical analysis (tokenize) and syntax analysis (parse) for PyCombinator."""

import re
import string

from src.buffer import Buffer
from src.expr import Literal, Name, CallExpr, LambdaExpr

_DELIMITERS = frozenset("(),:")
_KEYWORDS = frozenset({"lambda"})
_DIGITS = frozenset("0123456789")
_IDENT_START = frozenset(string.ascii_letters + "_")
_IDENT_BODY = _IDENT_START | _DIGITS
_NUMERAL_RE = re.compile(r"(?:[0-9]+\.?[0-9]*|\.[0-9]+)(?:[eE][+-]?[0-9]+)?")


# ---------------------------------------------------------------------------
# Lexer
# ---------------------------------------------------------------------------

def _scan_numeral(s, start):
    """Return the end index of a numeral-like run beginning at start."""
    n = len(s)
    j = start
    while j < n:
        c = s[j]
        if c in _IDENT_BODY or c == ".":
            j += 1
        elif c in "+-" and j > start and s[j - 1] in "eE":
            j += 1
        else:
            break
    return j


def _make_numeral(text):
    """Convert numeral text into a Python number or raise SyntaxError."""
    if _NUMERAL_RE.fullmatch(text) is None:
        raise SyntaxError(f"'{text}' is not a numeral")
    if any(c in text for c in ".eE"):
        return float(text)
    return int(text)


def tokenize(s: str) -> list:
    """Split source text into tokens.

    Numerals become Python numbers; every other token is a str.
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
        elif c in _DIGITS or (c == "." and i + 1 < n and s[i + 1] in _DIGITS):
            j = _scan_numeral(s, i)
            tokens.append(_make_numeral(s[i:j]))
            i = j
        elif c in _IDENT_START:
            j = i + 1
            while j < n and s[j] in _IDENT_BODY:
                j += 1
            tokens.append(s[i:j])
            i = j
        else:
            raise SyntaxError(f"'{c}' is not a token")
    return tokens


def next_token(src: Buffer):
    """Consume and return the next token from the buffer.

    Raises SyntaxError("Incomplete expression") if no tokens remain.
    """
    if not src.has_more():
        raise SyntaxError("Incomplete expression")
    return src.pop()


# ---------------------------------------------------------------------------
# Parser
# ---------------------------------------------------------------------------

def _is_number(tok):
    return isinstance(tok, (int, float)) and not isinstance(tok, bool)


def _is_name(tok):
    return isinstance(tok, str) and tok not in _DELIMITERS and tok not in _KEYWORDS


def _unexpected(tok):
    return SyntaxError(f"Unexpected token '{tok}'")


def _parse_expr(src: Buffer):
    """expr := primary ( '(' operands ')' )*"""
    expr = _parse_primary(src)
    while src.current() == "(":
        next_token(src)
        operands = _parse_operands(src)
        expr = CallExpr(expr, operands)
    return expr


def _parse_primary(src: Buffer):
    """primary := number | name | lambda-expression | '(' expr ')'"""
    tok = next_token(src)
    if _is_number(tok):
        return Literal(tok)
    if isinstance(tok, str) and tok == "lambda":
        parameters = _parse_params(src)
        body = _parse_expr(src)
        return LambdaExpr(parameters, body)
    if tok == "(":
        expr = _parse_expr(src)
        closing = next_token(src)
        if closing != ")":
            raise _unexpected(closing)
        return expr
    if _is_name(tok):
        return Name(tok)
    raise _unexpected(tok)


def _parse_params(src: Buffer):
    """Parse 'parameter list :' after the lambda keyword."""
    parameters = []
    if src.current() == ":":
        next_token(src)
        return parameters
    while True:
        tok = next_token(src)
        if not _is_name(tok):
            raise _unexpected(tok)
        if tok in parameters:
            raise SyntaxError(f"Duplicate parameter '{tok}'")
        parameters.append(tok)
        tok = next_token(src)
        if tok == ":":
            return parameters
        if tok != ",":
            raise _unexpected(tok)


def _parse_operands(src: Buffer):
    """Parse call operands after '(' up to and including ')'."""
    operands = []
    if src.current() == ")":
        next_token(src)
        return operands
    while True:
        operands.append(_parse_expr(src))
        tok = next_token(src)
        if tok == ")":
            return operands
        if tok != ",":
            raise _unexpected(tok)


def read(s: str):
    """Tokenize the string and parse exactly one expression from it."""
    src = Buffer(tokenize(s))
    expr = _parse_expr(src)
    if src.has_more():
        raise _unexpected(src.current())
    return expr
