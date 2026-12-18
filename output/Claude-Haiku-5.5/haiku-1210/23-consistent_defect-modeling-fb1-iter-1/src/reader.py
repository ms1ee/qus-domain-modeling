"""Lexer and parser for PyCombinator source text."""

import re

from src.buffer import Buffer
from src.expr import Literal, Name, CallExpr, LambdaExpr

_IDENT_RE = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")
_NUM_TAIL_RE = re.compile(r"[A-Za-z0-9_.]*")
_INT_RE = re.compile(r"-?[0-9]+")
_FLOAT_RE = re.compile(r"-?(?:[0-9]+\.[0-9]*|\.[0-9]+)")
_DIGITS = "0123456789"
_WHITESPACE = " \t\r\n\f\v"
_DELIMITERS = "(),:"


def _to_numeral(lexeme):
    """Convert a numeral lexeme to a Python int or float."""
    if _INT_RE.fullmatch(lexeme):
        return int(lexeme)
    if _FLOAT_RE.fullmatch(lexeme):
        return float(lexeme)
    raise SyntaxError(f"'{lexeme}' is not a numeral")


def tokenize(s):
    """Split source text into tokens.

    Numerals become Python numbers; every other token is a str.
    """
    tokens = []
    i = 0
    n = len(s)
    while i < n:
        c = s[i]
        if c in _WHITESPACE:
            i += 1
            continue
        if c in _DELIMITERS:
            tokens.append(c)
            i += 1
            continue
        if c in _IDENT_RE.pattern or c.isascii() and (c.isalpha() or c == "_"):
            match = _IDENT_RE.match(s, i)
            if match:
                tokens.append(match.group())
                i = match.end()
                continue
        is_numeral_start = (
            c in _DIGITS
            or c == "."
            or (c == "-" and i + 1 < n and (s[i + 1] in _DIGITS or s[i + 1] == "."))
        )
        if is_numeral_start:
            j = i + 1 if c == "-" else i
            end = _NUM_TAIL_RE.match(s, j).end()
            tokens.append(_to_numeral(s[i:end]))
            i = end
            continue
        raise SyntaxError(f"'{c}' is not a token")
    return tokens


def next_token(src: Buffer):
    """Consume and return the next token from the buffer."""
    return src.pop()


def _is_identifier(token):
    return (
        isinstance(token, str)
        and _IDENT_RE.fullmatch(token) is not None
        and token != "lambda"
    )


def _parse_primary(src: Buffer):
    token = next_token(src)
    if not isinstance(token, str):
        return Literal(token)
    if token == "(":
        expr = _parse_expr(src)
        closing = next_token(src)
        if closing != ")":
            raise SyntaxError(f"Unexpected token '{closing}'")
        return expr
    if token == "lambda":
        return _parse_lambda(src)
    if _is_identifier(token):
        return Name(token)
    raise SyntaxError(f"Unexpected token '{token}'")


def _parse_lambda(src: Buffer):
    parameters = []
    if src.current() == ":":
        src.pop()
    else:
        while True:
            token = next_token(src)
            if not _is_identifier(token):
                raise SyntaxError(f"Unexpected token '{token}'")
            parameters.append(token)
            token = next_token(src)
            if token == ":":
                break
            if token != ",":
                raise SyntaxError(f"Unexpected token '{token}'")
    body = _parse_expr(src)
    return LambdaExpr(parameters, body)


def _parse_arguments(src: Buffer):
    arguments = []
    if src.current() == ")":
        src.pop()
        return arguments
    while True:
        arguments.append(_parse_expr(src))
        token = next_token(src)
        if token == ")":
            return arguments
        if token != ",":
            raise SyntaxError(f"Unexpected token '{token}'")


def _parse_expr(src: Buffer):
    expr = _parse_primary(src)
    while src.current() == "(":
        src.pop()
        operands = _parse_arguments(src)
        expr = CallExpr(expr, operands)
    return expr


def read(s: str):
    """Tokenize the string and parse exactly one expression from it."""
    src = Buffer(tokenize(s))
    if not src.has_more():
        raise SyntaxError("Incomplete expression")
    expr = _parse_expr(src)
    if src.has_more():
        raise SyntaxError(f"Unexpected token '{src.current()}'")
    return expr
