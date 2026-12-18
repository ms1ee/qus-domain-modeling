"""Lexical analysis and parsing of PyCombinator source text."""

import re

from src.buffer import Buffer
from src.expr import Literal, Name, CallExpr, LambdaExpr

_NUMERAL_RE = re.compile(r"-?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)")
_IDENT_RE = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")
_DELIMITERS = "(),:"
_KEYWORDS = ("lambda",)
_INCOMPLETE = "Incomplete expression"


def _is_digit(c):
    return "0" <= c <= "9"


def _is_alpha(c):
    return ("a" <= c <= "z") or ("A" <= c <= "Z")


def _is_numeral_char(c):
    return _is_digit(c) or _is_alpha(c) or c == "."


def _is_ident_start(c):
    return _is_alpha(c) or c == "_"


def _is_ident_char(c):
    return _is_alpha(c) or _is_digit(c) or c == "_"


def _parse_numeral(text):
    """Convert numeral text to an int or float, or raise SyntaxError."""
    if not _NUMERAL_RE.fullmatch(text):
        raise SyntaxError(f"'{text}' is not a numeral")
    if "." in text:
        return float(text)
    return int(text)


def tokenize(s):
    """Split source text into tokens.

    Numeral tokens are returned as Python numbers; every other token is a str.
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
        elif _is_digit(c) or c == "." or c == "-":
            start = i
            j = i + 1 if c == "-" else i
            while j < n and _is_numeral_char(s[j]):
                j += 1
            tokens.append(_parse_numeral(s[start:j]))
            i = j
        elif _is_ident_start(c):
            j = i + 1
            while j < n and _is_ident_char(s[j]):
                j += 1
            tokens.append(s[i:j])
            i = j
        else:
            raise SyntaxError(f"'{c}' is not a token")
    return tokens


def next_token(src: Buffer):
    """Consume and return the next token of the buffer.

    Raises SyntaxError if the buffer is exhausted.
    """
    if not src.has_more():
        raise SyntaxError(_INCOMPLETE)
    return src.pop()


def _is_number(token):
    return isinstance(token, (int, float))


def _is_identifier(token):
    return (
        isinstance(token, str)
        and _IDENT_RE.fullmatch(token) is not None
        and token not in _KEYWORDS
    )


def _unexpected(token):
    return SyntaxError(f"Unexpected token '{token}'")


def _read_expr(src):
    """Read an expression including any trailing call suffixes."""
    expr = _read_atom(src)
    while src.has_more() and src.current() == "(":
        src.pop()
        operands = _read_operands(src)
        expr = CallExpr(expr, operands)
    return expr


def _read_atom(src):
    """Read a primary expression: literal, name, parenthesized, or lambda."""
    token = next_token(src)
    if _is_number(token):
        return Literal(token)
    if token == "lambda":
        return _read_lambda(src)
    if token == "(":
        expr = _read_expr(src)
        closing = next_token(src)
        if closing != ")":
            raise _unexpected(closing)
        return expr
    if _is_identifier(token):
        return Name(token)
    raise _unexpected(token)


def _read_operands(src):
    """Read call operands up to and including the closing parenthesis."""
    operands = []
    if src.has_more() and src.current() == ")":
        src.pop()
        return operands
    while True:
        operands.append(_read_expr(src))
        token = next_token(src)
        if token == ")":
            return operands
        if token != ",":
            raise _unexpected(token)


def _read_lambda(src):
    """Read a lambda after the 'lambda' keyword."""
    params = []
    token = next_token(src)
    if token == ":":
        return LambdaExpr(params, _read_expr(src))
    while True:
        if not _is_identifier(token):
            raise _unexpected(token)
        params.append(token)
        token = next_token(src)
        if token == ":":
            break
        if token != ",":
            raise _unexpected(token)
        token = next_token(src)
    return LambdaExpr(params, _read_expr(src))


def read(s: str):
    """Tokenize the string and parse exactly one expression from it."""
    src = Buffer(tokenize(s))
    expr = _read_expr(src)
    if src.has_more():
        raise _unexpected(src.current())
    return expr
