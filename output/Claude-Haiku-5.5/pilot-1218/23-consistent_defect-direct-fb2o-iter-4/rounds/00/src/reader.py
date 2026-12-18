"""Lexical analysis and syntax analysis for PyCombinator.

Grammar (informal):
    expr      := primary ( '(' [ expr ( ',' expr )* ] ')' )*
    primary   := NUMBER | NAME | '(' expr ')' | 'lambda' [ params ] ':' expr
    params    := NAME ( ',' NAME )*
"""

import re

from src.buffer import Buffer
from src.expr import Literal, Name, CallExpr, LambdaExpr

DELIMITERS = ("(", ")", ",", ":")
KEYWORD_LAMBDA = "lambda"

_INT_PATTERN = re.compile(r"-?[0-9]+")
_FLOAT_PATTERN = re.compile(r"-?(?:[0-9]+\.[0-9]*|\.[0-9]+)")


def _parse_numeral(text):
    """Convert a numeral text into a Python int or float."""
    if _INT_PATTERN.fullmatch(text):
        return int(text)
    if _FLOAT_PATTERN.fullmatch(text):
        return float(text)
    raise SyntaxError(f"'{text}' is not a numeral")


def tokenize(s):
    """Split the input string into tokens.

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
        if c in DELIMITERS:
            tokens.append(c)
            i += 1
            continue
        if c.isalpha() or c == "_":
            j = i + 1
            while j < n and (s[j].isalnum() or s[j] == "_"):
                j += 1
            tokens.append(s[i:j])
            i = j
            continue
        starts_numeral = c.isdigit() or (
            c in "-." and i + 1 < n and (s[i + 1].isdigit() or s[i + 1] == ".")
        )
        if starts_numeral:
            j = i + 1
            while j < n and not s[j].isspace() and s[j] not in DELIMITERS:
                j += 1
            tokens.append(_parse_numeral(s[i:j]))
            i = j
            continue
        raise SyntaxError(f"'{c}' is not a token")
    return tokens


def next_token(src: Buffer):
    """Consume and return the next token of the buffer.

    Raises SyntaxError("Incomplete expression") if no tokens remain.
    """
    if not src.has_more():
        raise SyntaxError("Incomplete expression")
    return src.pop()


def _expect(src: Buffer, expected):
    """Consume the expected delimiter or raise a SyntaxError."""
    if not src.has_more():
        raise SyntaxError("Incomplete expression")
    token = src.pop()
    if token != expected:
        raise SyntaxError(f"Expected '{expected}' but found '{token}'")


def _is_identifier(token):
    return isinstance(token, str) and token.isidentifier() and token != KEYWORD_LAMBDA


def _read_lambda(src: Buffer):
    """Parse the remainder of a lambda expression after the 'lambda' keyword."""
    parameters = []
    if src.current() != ":":
        while True:
            name = next_token(src)
            if not _is_identifier(name):
                raise SyntaxError(f"'{name}' is not a valid parameter name")
            parameters.append(name)
            if src.current() == ",":
                src.pop()
                continue
            break
    _expect(src, ":")
    body = _read_expr(src)
    return LambdaExpr(parameters, body)


def _read_primary(src: Buffer):
    token = next_token(src)
    if isinstance(token, (int, float)):
        return Literal(token)
    if token == "(":
        inner = _read_expr(src)
        _expect(src, ")")
        return inner
    if token == KEYWORD_LAMBDA:
        return _read_lambda(src)
    if token in DELIMITERS:
        raise SyntaxError(f"Unexpected token '{token}'")
    if isinstance(token, str):
        return Name(token)
    raise SyntaxError(f"Unexpected token '{token}'")


def _read_expr(src: Buffer):
    """Parse one expression, including any trailing call suffixes."""
    expr = _read_primary(src)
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
    expr = _read_expr(src)
    if src.has_more():
        raise SyntaxError(f"Unexpected token '{src.current()}'")
    return expr
