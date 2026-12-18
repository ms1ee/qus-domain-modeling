"""Lexical analysis and syntax analysis for PyCombinator."""

import re
import string

from src.buffer import Buffer
from src.expr import CallExpr, LambdaExpr, Literal, Name

DIGITS = string.digits
ASCII_LETTERS = string.ascii_letters
IDENT_START = ASCII_LETTERS + "_"
IDENT_CHARS = ASCII_LETTERS + DIGITS + "_"
NUMERAL_CHARS = ASCII_LETTERS + DIGITS + "._"
WHITESPACE = " \t\r\n\f\v"
PUNCTUATION = "(),:"
KEYWORDS = ("lambda",)

NUMERAL_RE = re.compile(r"-?(?:[0-9]+\.?[0-9]*|\.[0-9]+)")


def _starts_numeral(s, i):
    """Return True if a numeral begins at position i of s."""
    n = len(s)
    k = i + 1 if s[i] == "-" else i
    if k >= n:
        return False
    c = s[k]
    if c in DIGITS:
        return True
    if c == "." and k + 1 < n and s[k + 1] in DIGITS:
        return True
    return False


def _convert_numeral(text):
    """Convert numeral text to a Python number or raise SyntaxError."""
    if NUMERAL_RE.fullmatch(text):
        if "." in text:
            return float(text)
        return int(text)
    raise SyntaxError(f"'{text}' is not a numeral")


def tokenize(s):
    """Split s into tokens.

    Numerals are returned as Python numbers; every other token is a str.
    """
    tokens = []
    i = 0
    n = len(s)
    while i < n:
        ch = s[i]
        if ch in WHITESPACE:
            i += 1
        elif ch in PUNCTUATION:
            tokens.append(ch)
            i += 1
        elif _starts_numeral(s, i):
            j = i + 1 if ch == "-" else i
            while j < n and s[j] in NUMERAL_CHARS:
                j += 1
            tokens.append(_convert_numeral(s[i:j]))
            i = j
        elif ch in IDENT_START:
            j = i + 1
            while j < n and s[j] in IDENT_CHARS:
                j += 1
            tokens.append(s[i:j])
            i = j
        else:
            raise SyntaxError(f"'{ch}' is not a token")
    return tokens


def next_token(src):
    """Consume and return the next token of the buffer."""
    if not src.has_more():
        raise SyntaxError("Incomplete expression")
    return src.pop()


def _unexpected(token):
    return SyntaxError(f"Unexpected token '{token}'")


def _is_number(token):
    return isinstance(token, (int, float)) and not isinstance(token, bool)


def _is_name(token):
    return (
        isinstance(token, str)
        and token not in PUNCTUATION
        and token not in KEYWORDS
        and token != ""
        and (token[0] in IDENT_START)
    )


def _expect(src, expected):
    token = next_token(src)
    if token != expected:
        raise _unexpected(token)


def _parse_operands(src):
    """Parse call operands after '(' up to and including ')'."""
    operands = []
    if src.current() == ")":
        src.pop()
        return operands
    while True:
        operands.append(_parse_expr(src))
        token = next_token(src)
        if token == ")":
            return operands
        if token != ",":
            raise _unexpected(token)


def _parse_lambda(src):
    """Parse a lambda expression after the 'lambda' keyword."""
    params = []
    token = next_token(src)
    if token != ":":
        while True:
            if not _is_name(token):
                raise _unexpected(token)
            params.append(token)
            token = next_token(src)
            if token == ":":
                break
            if token != ",":
                raise _unexpected(token)
            token = next_token(src)
    body = _parse_expr(src)
    return LambdaExpr(params, body)


def _parse_primary(src):
    token = next_token(src)
    if _is_number(token):
        return Literal(token)
    if token == "(":
        expr = _parse_expr(src)
        _expect(src, ")")
        return expr
    if token == "lambda":
        return _parse_lambda(src)
    if _is_name(token):
        return Name(token)
    raise _unexpected(token)


def _parse_expr(src):
    expr = _parse_primary(src)
    while src.current() == "(":
        src.pop()
        operands = _parse_operands(src)
        expr = CallExpr(expr, operands)
    return expr


def read(s):
    """Tokenize s and parse exactly one expression from it."""
    src = Buffer(tokenize(s))
    expr = _parse_expr(src)
    if src.has_more():
        raise _unexpected(src.current())
    return expr
