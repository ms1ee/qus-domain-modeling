"""Lexical and syntactic analysis for PyCombinator."""

import re

from src.buffer import Buffer
from src.expr import Literal, Name, CallExpr, LambdaExpr

DELIMITERS = ("(", ")", ",", ":")
KEYWORDS = ("lambda",)
OPERATOR_CHARS = "+-*/%<>=!&|^~"

_NUMERAL_RE = re.compile(
    r"[0-9]+"
    r"|[0-9]+\.[0-9]*(?:[eE][+-]?[0-9]+)?"
    r"|[0-9]+[eE][+-]?[0-9]+"
    r"|\.[0-9]+(?:[eE][+-]?[0-9]+)?"
)
_INT_RE = re.compile(r"[0-9]+")


def _parse_numeral(text):
    """Convert numeral text into a Python int or float."""
    if not _NUMERAL_RE.fullmatch(text):
        raise SyntaxError(f"'{text}' is not a numeral")
    if _INT_RE.fullmatch(text):
        return int(text)
    return float(text)


def _is_digit(c):
    return "0" <= c <= "9"


def tokenize(s):
    """Split a string into tokens.

    Numerals become Python numbers; every other token becomes a str.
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
        if _is_digit(c) or (c == "." and i + 1 < n and _is_digit(s[i + 1])):
            j = i
            while j < n and (
                s[j].isalnum()
                or s[j] == "."
                or (s[j] in "+-" and j > i and s[j - 1] in "eE")
            ):
                j += 1
            tokens.append(_parse_numeral(s[i:j]))
            i = j
            continue
        if c.isalpha() or c == "_":
            j = i
            while j < n and (s[j].isalnum() or s[j] == "_"):
                j += 1
            tokens.append(s[i:j])
            i = j
            continue
        if c in OPERATOR_CHARS:
            j = i
            while j < n and s[j] in OPERATOR_CHARS:
                j += 1
            tokens.append(s[i:j])
            i = j
            continue
        raise SyntaxError(f"'{c}' is not a token")
    return tokens


def next_token(src: Buffer):
    """Consume and return the next token of the buffer."""
    if src.current() is None:
        raise SyntaxError("Incomplete expression")
    return src.pop()


def _is_name(tok):
    return isinstance(tok, str) and tok not in DELIMITERS and tok not in KEYWORDS


def _expect(src, expected):
    tok = next_token(src)
    if tok != expected:
        raise SyntaxError(f"Unexpected token '{tok}', expected '{expected}'")


def _read_operands(src):
    """Read call operands; the opening '(' has already been consumed."""
    operands = []
    if src.current() == ")":
        src.pop()
        return operands
    while True:
        operands.append(_read_expr(src))
        tok = next_token(src)
        if tok == ")":
            return operands
        if tok != ",":
            raise SyntaxError(f"Unexpected token '{tok}'")


def _read_lambda(src):
    """Read a lambda expression; the 'lambda' keyword has already been consumed."""
    params = []
    tok = next_token(src)
    if tok == ":":
        return LambdaExpr(params, _read_expr(src))
    while True:
        if not _is_name(tok):
            raise SyntaxError(f"Unexpected token '{tok}' in lambda parameters")
        params.append(tok)
        tok = next_token(src)
        if tok == ":":
            break
        if tok != ",":
            raise SyntaxError(f"Unexpected token '{tok}' in lambda parameters")
        tok = next_token(src)
    return LambdaExpr(params, _read_expr(src))


def _read_expr(src):
    """Parse one expression from the buffer."""
    tok = next_token(src)
    if tok == "lambda":
        expr = _read_lambda(src)
    elif tok == "(":
        expr = _read_expr(src)
        _expect(src, ")")
    elif isinstance(tok, str) and tok not in DELIMITERS and tok not in KEYWORDS:
        expr = Name(tok)
    elif isinstance(tok, (int, float)) and not isinstance(tok, bool):
        expr = Literal(tok)
    else:
        raise SyntaxError(f"Unexpected token '{tok}'")
    while src.current() == "(":
        src.pop()
        operands = _read_operands(src)
        expr = CallExpr(expr, operands)
    return expr


def read(s: str):
    """Tokenize the string and parse exactly one expression from it."""
    src = Buffer(tokenize(s))
    expr = _read_expr(src)
    if src.current() is not None:
        raise SyntaxError(f"Unexpected token '{src.current()}' after expression")
    return expr
