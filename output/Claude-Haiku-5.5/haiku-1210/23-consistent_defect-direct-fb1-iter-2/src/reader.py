"""Lexical and syntactic analysis for PyCombinator."""

import re

from src.buffer import Buffer
from src.expr import Literal, Name, CallExpr, LambdaExpr

_DIGITS = "0123456789"
_DELIMITERS = "(),:"
_NUMERAL_RE = re.compile(r"-?[0-9]+(\.[0-9]+)?")
_IDENT_RE = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")
_KEYWORDS = {"lambda"}


def _is_name(tok):
    """True if tok is a valid identifier token (not a keyword)."""
    return (isinstance(tok, str)
            and tok not in _KEYWORDS
            and _IDENT_RE.fullmatch(tok) is not None)


def tokenize(s):
    """Convert a string into a list of tokens.

    Numeral tokens are Python numbers (int or float); every other token is a str.
    Raises SyntaxError for characters that cannot start a token and for
    malformed numerals.
    """
    tokens = []
    i = 0
    n = len(s)
    while i < n:
        c = s[i]
        if c.isspace():
            i += 1
            continue
        if c in _DELIMITERS:
            tokens.append(c)
            i += 1
            continue
        if c in _DIGITS or (c == "-" and i + 1 < n and s[i + 1] in _DIGITS):
            j = i + 1
            while j < n and s[j].isascii() and (s[j].isalnum() or s[j] in "._"):
                j += 1
            text = s[i:j]
            if not _NUMERAL_RE.fullmatch(text):
                raise SyntaxError(f"'{text}' is not a numeral")
            if "." in text:
                tokens.append(float(text))
            else:
                tokens.append(int(text))
            i = j
            continue
        if c.isascii() and (c.isalpha() or c == "_"):
            m = _IDENT_RE.match(s, i)
            tokens.append(m.group())
            i = m.end()
            continue
        raise SyntaxError(f"'{c}' is not a token")
    return tokens


def next_token(src: Buffer):
    """Consume and return the next token of src.

    Raises SyntaxError("Incomplete expression") if no tokens remain.
    """
    tok = src.pop()
    if tok is None:
        raise SyntaxError("Incomplete expression")
    return tok


def _expect(src, expected):
    tok = next_token(src)
    if tok != expected:
        raise SyntaxError(f"Expected '{expected}' but got '{tok}'")


def _expect_name(src):
    tok = next_token(src)
    if not _is_name(tok):
        raise SyntaxError(f"Expected a name but got '{tok}'")
    return tok


def _parse(src):
    """Parse one expression from the buffer src."""
    tok = next_token(src)

    if tok == "lambda" and isinstance(tok, str):
        params = []
        if src.current() != ":":
            params.append(_expect_name(src))
            while src.current() == ",":
                src.pop()
                params.append(_expect_name(src))
        _expect(src, ":")
        body = _parse(src)
        return LambdaExpr(params, body)

    if tok == "(" and isinstance(tok, str):
        expr = _parse(src)
        _expect(src, ")")
    elif isinstance(tok, (int, float)):
        expr = Literal(tok)
    elif _is_name(tok):
        expr = Name(tok)
    else:
        raise SyntaxError(f"Unexpected token '{tok}'")

    # Call expressions: operator followed by a parenthesized operand list.
    while src.current() == "(":
        src.pop()
        operands = []
        if src.current() != ")":
            operands.append(_parse(src))
            while src.current() == ",":
                src.pop()
                operands.append(_parse(src))
        _expect(src, ")")
        expr = CallExpr(expr, operands)
    return expr


def read(s: str):
    """Tokenize the string s and parse exactly one expression from it."""
    src = Buffer(tokenize(s))
    if src.current() is None:
        raise SyntaxError("Incomplete expression")
    expr = _parse(src)
    if src.current() is not None:
        raise SyntaxError(f"Unexpected token '{src.current()}' after expression")
    return expr
