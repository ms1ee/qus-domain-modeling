"""Lexer and parser for PyCombinator."""

import re

from src.buffer import Buffer
from src.expr import Literal, Name, CallExpr, LambdaExpr

_NUMERAL_PATTERN = re.compile(r"[0-9]+(\.[0-9]*)?|\.[0-9]+")
_PUNCTUATION = "(),:"


def _syntax_error(message, column=None, line=1):
    """Create a SyntaxError carrying location information."""
    err = SyntaxError(message)
    err.lineno = line
    err.offset = None if column is None else column + 1
    return err


def _is_ascii_digit(c):
    return "0" <= c <= "9"


def _is_identifier_start(c):
    return c.isascii() and (c.isalpha() or c == "_")


def _is_identifier_part(c):
    return c.isascii() and (c.isalnum() or c == "_")


def _parse_numeral(text, column):
    """Convert numeral text into an int or float, or raise SyntaxError."""
    if _NUMERAL_PATTERN.fullmatch(text) is None:
        raise _syntax_error(f"'{text}' is not a numeral", column)
    if "." in text:
        return float(text)
    return int(text)


def tokenize(s):
    """Split the string into tokens.

    Numeral tokens are returned as Python numbers; every other token is a str.
    """
    tokens = []
    i = 0
    n = len(s)
    while i < n:
        c = s[i]
        if c.isspace():
            i += 1
            continue
        if c in _PUNCTUATION:
            tokens.append(c)
            i += 1
            continue
        if _is_ascii_digit(c) or (c == "." and i + 1 < n and _is_ascii_digit(s[i + 1])):
            j = i
            while j < n and (_is_identifier_part(s[j]) or s[j] == "."):
                j += 1
            tokens.append(_parse_numeral(s[i:j], i))
            i = j
            continue
        if _is_identifier_start(c):
            j = i
            while j < n and _is_identifier_part(s[j]):
                j += 1
            tokens.append(s[i:j])
            i = j
            continue
        raise _syntax_error(f"'{c}' is not a token", i)
    return tokens


def next_token(src: Buffer):
    """Consume and return the next token of the buffer, or None if exhausted."""
    return src.pop()


def _is_number(token):
    return isinstance(token, (int, float)) and not isinstance(token, bool)


def _is_name(token):
    return (
        isinstance(token, str)
        and token != "lambda"
        and len(token) > 0
        and (token[0].isalpha() or token[0] == "_")
    )


def _unexpected(token):
    return SyntaxError(f"Unexpected token '{token}'")


def _expect(src):
    if not src.has_more():
        raise SyntaxError("Incomplete expression")
    return next_token(src)


def _parse_expr(src):
    if not src.has_more():
        raise SyntaxError("Incomplete expression")
    token = src.current()
    if isinstance(token, str) and token == "lambda":
        return _parse_lambda(src)
    expr = _parse_atom(src)
    while src.has_more() and isinstance(src.current(), str) and src.current() == "(":
        next_token(src)
        operands = _parse_operands(src)
        expr = CallExpr(expr, operands)
    return expr


def _parse_atom(src):
    token = _expect(src)
    if _is_number(token):
        return Literal(token)
    if isinstance(token, str) and token == "(":
        expr = _parse_expr(src)
        closing = _expect(src)
        if not (isinstance(closing, str) and closing == ")"):
            raise _unexpected(closing)
        return expr
    if _is_name(token):
        return Name(token)
    raise _unexpected(token)


def _parse_operands(src):
    """Parse call operands; the opening parenthesis has already been consumed."""
    operands = []
    if src.has_more() and isinstance(src.current(), str) and src.current() == ")":
        next_token(src)
        return operands
    while True:
        operands.append(_parse_expr(src))
        token = _expect(src)
        if isinstance(token, str) and token == ")":
            return operands
        if isinstance(token, str) and token == ",":
            continue
        raise _unexpected(token)


def _parse_lambda(src):
    next_token(src)  # consume 'lambda'
    parameters = []
    if src.has_more() and isinstance(src.current(), str) and src.current() == ":":
        next_token(src)
    else:
        while True:
            token = _expect(src)
            if not _is_name(token):
                raise _unexpected(token)
            parameters.append(token)
            token = _expect(src)
            if isinstance(token, str) and token == ":":
                break
            if isinstance(token, str) and token == ",":
                continue
            raise _unexpected(token)
    body = _parse_expr(src)
    return LambdaExpr(parameters, body)


def read(s: str):
    """Tokenize the string and parse exactly one expression from it."""
    tokens = tokenize(s)
    src = Buffer(tokens)
    expr = _parse_expr(src)
    if src.has_more():
        raise _unexpected(src.current())
    return expr
