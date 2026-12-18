"""Lexical and syntactic analysis for PyCombinator."""

import re

from src.buffer import Buffer
from src.expr import CallExpr, LambdaExpr, Literal, Name

_DELIMITERS = ("(", ")", ",", ":")
_KEYWORDS = ("lambda", "fn")
_DIGITS = "0123456789"
_NUMERAL_RE = re.compile(r"-?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)")
_IDENT_RE = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")


def _is_digit(ch):
    return len(ch) == 1 and ch in _DIGITS


def _is_word_char(ch):
    return ch == "_" or (ch.isascii() and ch.isalnum())


def next_token(src):
    """Consume and return the next token from a Buffer, or None at the end."""
    return src.pop()


def tokenize(s):
    """Split a string into tokens.

    Numerals become Python int or float values; every other token is a str.
    Raises SyntaxError for characters that are not tokens or malformed numerals.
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
        nxt = s[i + 1] if i + 1 < n else ""
        starts_numeral = (
            _is_digit(c)
            or (c == "-" and (_is_digit(nxt) or nxt == "."))
            or (c == "." and _is_digit(nxt))
        )
        if starts_numeral:
            j = i + 1
            while j < n and (_is_word_char(s[j]) or s[j] == "."):
                j += 1
            text = s[i:j]
            if not _NUMERAL_RE.fullmatch(text):
                raise SyntaxError(f"'{text}' is not a numeral")
            tokens.append(float(text) if "." in text else int(text))
            i = j
            continue
        if c == "_" or (c.isascii() and c.isalpha()):
            j = i + 1
            while j < n and _is_word_char(s[j]):
                j += 1
            tokens.append(s[i:j])
            i = j
            continue
        raise SyntaxError(f"'{c}' is not a token")
    return tokens


def _is_number(token):
    return isinstance(token, (int, float))


def _is_identifier(token):
    return (
        isinstance(token, str)
        and token not in _DELIMITERS
        and token not in _KEYWORDS
        and _IDENT_RE.fullmatch(token) is not None
    )


def _unexpected(token):
    """Build the SyntaxError message for an unexpected token (None = end of input)."""
    if token is None:
        return "Incomplete expression"
    return f"Unexpected token '{token}'"


def _expect(src, expected):
    token = src.pop()
    if token != expected:
        raise SyntaxError(_unexpected(token))


def _parse_expression(src):
    token = src.pop()
    if token is None:
        raise SyntaxError("Incomplete expression")
    if _is_number(token):
        expr = Literal(token)
    elif token == "(":
        expr = _parse_expression(src)
        _expect(src, ")")
    elif token in _KEYWORDS:
        expr = _parse_lambda(src)
    elif _is_identifier(token):
        expr = Name(token)
    else:
        raise SyntaxError(_unexpected(token))
    while src.current() == "(":
        src.pop()
        expr = CallExpr(expr, _parse_operands(src))
    return expr


def _parse_operands(src):
    operands = []
    if src.current() == ")":
        src.pop()
        return operands
    while True:
        operands.append(_parse_expression(src))
        token = src.pop()
        if token == ")":
            return operands
        if token == ",":
            continue
        raise SyntaxError(_unexpected(token))


def _parse_lambda(src):
    parameters = []
    if src.current() == ":":
        src.pop()
    else:
        while True:
            token = src.pop()
            if token is None:
                raise SyntaxError("Incomplete expression")
            if not _is_identifier(token):
                raise SyntaxError(_unexpected(token))
            if token in parameters:
                raise SyntaxError(f"Duplicate parameter '{token}'")
            parameters.append(token)
            token = src.pop()
            if token == ":":
                break
            if token == ",":
                continue
            raise SyntaxError(_unexpected(token))
    body = _parse_expression(src)
    return LambdaExpr(parameters, body)


def read(s):
    """Tokenize a string and parse exactly one expression from it."""
    src = Buffer(tokenize(s))
    expr = _parse_expression(src)
    if src.has_more():
        raise SyntaxError(_unexpected(src.current()))
    return expr
