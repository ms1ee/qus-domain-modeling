"""Lexical analysis (tokenize) and syntactic analysis (read) of PyCombinator."""

import re
import string

from src.buffer import Buffer
from src.expr import Literal, Name, CallExpr, LambdaExpr

DELIMITERS = ("(", ")", ",", ":")
KEYWORDS = ("lambda",)

_DIGITS = "0123456789"
_ALNUM = string.ascii_letters + string.digits + "_"
_NUMERAL_RE = re.compile(r"(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?")
_INT_RE = re.compile(r"[0-9]+")
_IDENT_RE = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")


def _is_identifier(tok):
    return (
        isinstance(tok, str)
        and _IDENT_RE.fullmatch(tok) is not None
        and tok not in KEYWORDS
    )


def _to_number(text):
    if _INT_RE.fullmatch(text):
        return int(text)
    return float(text)


def tokenize(s):
    """Split the source string into tokens.

    Numerals become Python numbers; every other token is a str.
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
        if c in _DIGITS or (c == "." and i + 1 < n and s[i + 1] in _DIGITS):
            j = i + 1
            while j < n:
                d = s[j]
                if d in _ALNUM or d == ".":
                    j += 1
                elif d in "+-" and s[j - 1] in "eE":
                    j += 1
                else:
                    break
            text = s[i:j]
            if not _NUMERAL_RE.fullmatch(text):
                raise SyntaxError(f"'{text}' is not a numeral")
            tokens.append(_to_number(text))
            i = j
            continue
        if c in string.ascii_letters or c == "_":
            j = i + 1
            while j < n and s[j] in _ALNUM:
                j += 1
            tokens.append(s[i:j])
            i = j
            continue
        raise SyntaxError(f"'{c}' is not a token")
    return tokens


def next_token(src: Buffer):
    """Consume and return the next token of the buffer."""
    if not src.has_more():
        raise SyntaxError("Incomplete expression")
    return src.pop()


def _expect(src, expected):
    got = next_token(src)
    if got != expected:
        raise SyntaxError(f"Expected '{expected}' but got '{got}'")


def _read_lambda(src):
    params = []
    if src.current() != ":":
        while True:
            p = next_token(src)
            if not _is_identifier(p):
                raise SyntaxError(f"'{p}' is not a parameter name")
            params.append(p)
            if src.current() == ",":
                src.pop()
                continue
            break
    _expect(src, ":")
    body = _read_expr(src)
    return LambdaExpr(params, body)


def _read_expr(src):
    tok = next_token(src)
    if isinstance(tok, str) and tok == "lambda":
        expr = _read_lambda(src)
    elif isinstance(tok, str) and tok == "(":
        expr = _read_expr(src)
        _expect(src, ")")
    elif isinstance(tok, str) and _is_identifier(tok):
        expr = Name(tok)
    elif not isinstance(tok, str):
        expr = Literal(tok)
    else:
        raise SyntaxError(f"Unexpected token '{tok}'")

    # Call expressions: operator(operand, ...), possibly chained.
    while src.current() == "(":
        src.pop()
        operands = []
        if src.current() != ")":
            operands.append(_read_expr(src))
            while src.current() == ",":
                src.pop()
                operands.append(_read_expr(src))
        _expect(src, ")")
        expr = CallExpr(expr, operands)
    return expr


def read(s: str):
    """Tokenize the string and parse exactly one expression from it."""
    src = Buffer(tokenize(s))
    if not src.has_more():
        raise SyntaxError("Incomplete expression")
    expr = _read_expr(src)
    if src.has_more():
        raise SyntaxError(f"Unexpected token '{src.current()}' after expression")
    return expr
