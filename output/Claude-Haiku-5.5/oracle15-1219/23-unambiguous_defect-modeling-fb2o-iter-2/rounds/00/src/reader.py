"""Lexer and parser for PyCombinator source text."""

import re

from src.buffer import Buffer
from src.expr import Literal, Name, CallExpr, LambdaExpr


_IDENTIFIER = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")
_NUMERAL_CHARS = frozenset(
    "0123456789abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ_."
)
_DIGITS = frozenset("0123456789")
_DELIMITERS = frozenset("(),:")
_KEYWORDS = frozenset({"lambda"})


def _parse_numeral(text):
    """Convert numeral text to an int or float, or raise SyntaxError."""
    try:
        return int(text)
    except ValueError:
        pass
    try:
        return float(text)
    except ValueError:
        raise SyntaxError(f"'{text}' is not a numeral") from None


def tokenize(s):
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
        elif c == "_" or ("a" <= c <= "z") or ("A" <= c <= "Z"):
            m = _IDENTIFIER.match(s, i)
            tokens.append(m.group(0))
            i = m.end()
        elif c in _DIGITS or (c == "." and i + 1 < n and s[i + 1] in _DIGITS):
            j = i
            while j < n:
                ch = s[j]
                if ch in _NUMERAL_CHARS:
                    j += 1
                elif ch in "+-" and j > i and s[j - 1] in "eE":
                    j += 1
                else:
                    break
            tokens.append(_parse_numeral(s[i:j]))
            i = j
        else:
            raise SyntaxError(f"'{c}' is not a token")
    return tokens


def next_token(src: Buffer):
    """Consume and return the next token of the buffer."""
    tok = src.current()
    if tok is None:
        raise SyntaxError("Incomplete expression")
    src.pop()
    return tok


def _is_identifier(tok):
    return (
        isinstance(tok, str)
        and tok not in _KEYWORDS
        and tok not in _DELIMITERS
        and _IDENTIFIER.fullmatch(tok) is not None
    )


def _expect(src: Buffer, expected):
    tok = next_token(src)
    if tok != expected:
        raise SyntaxError(f"Unexpected token '{tok}', expected '{expected}'")


def _parse_lambda(src: Buffer):
    next_token(src)  # consume 'lambda'
    params = []
    if src.current() != ":":
        while True:
            tok = next_token(src)
            if not _is_identifier(tok):
                raise SyntaxError(f"Unexpected token '{tok}'")
            params.append(tok)
            if src.current() == ",":
                src.pop()
                continue
            break
    _expect(src, ":")
    body = _parse_expression(src)
    return LambdaExpr(params, body)


def _parse_operands(src: Buffer):
    """Parse call arguments; the opening '(' has already been consumed."""
    operands = []
    if src.current() == ")":
        src.pop()
        return operands
    while True:
        operands.append(_parse_expression(src))
        tok = next_token(src)
        if tok == ")":
            return operands
        if tok != ",":
            raise SyntaxError(f"Unexpected token '{tok}'")


def _parse_expression(src: Buffer):
    tok = src.current()
    if tok is None:
        raise SyntaxError("Incomplete expression")
    if isinstance(tok, (int, float)):
        src.pop()
        expr = Literal(tok)
    elif tok == "lambda":
        expr = _parse_lambda(src)
    elif tok == "(":
        src.pop()
        expr = _parse_expression(src)
        _expect(src, ")")
    elif _is_identifier(tok):
        src.pop()
        expr = Name(tok)
    else:
        raise SyntaxError(f"Unexpected token '{tok}'")

    while src.current() == "(":
        src.pop()
        expr = CallExpr(expr, _parse_operands(src))
    return expr


def parse(src: Buffer):
    """Parse one expression from a token buffer, leaving any remaining tokens."""
    return _parse_expression(src)


def read(s: str):
    """Tokenize the string and parse one expression from it."""
    return parse(Buffer(tokenize(s)))
