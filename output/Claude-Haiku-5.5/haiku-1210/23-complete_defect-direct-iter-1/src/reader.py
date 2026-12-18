"""Lexer and parser for PyCombinator source code."""

import re
import string

from src.buffer import Buffer
from src.expr import CallExpr, LambdaExpr, Literal, Name

WHITESPACE = " \t\r\n\f\v"
DELIMITERS = "(),:"
IDENT_START = string.ascii_letters + "_"
IDENT_CHARS = string.ascii_letters + string.digits + "_"
DIGITS = string.digits
INT_PATTERN = re.compile(r"[0-9]+")
FLOAT_PATTERN = re.compile(r"[0-9]+\.[0-9]*|\.[0-9]+")


def next_token(src: Buffer):
    """Read the next token from src.

    Returns a Python number for numerals, a str for every other token,
    or None when the input is exhausted.
    """
    while src.current() is not None and src.current() in WHITESPACE:
        src.pop()
    char = src.current()
    if char is None:
        return None

    if char in DELIMITERS:
        src.pop()
        return char

    if char in IDENT_START:
        text = []
        while src.current() is not None and src.current() in IDENT_CHARS:
            text.append(src.pop())
        return "".join(text)

    if char in DIGITS or char == ".":
        text = []
        while src.current() is not None and (
            src.current() in IDENT_CHARS or src.current() == "."
        ):
            text.append(src.pop())
        word = "".join(text)
        if INT_PATTERN.fullmatch(word):
            return int(word)
        if FLOAT_PATTERN.fullmatch(word):
            return float(word)
        raise SyntaxError(f"'{word}' is not a numeral")

    raise SyntaxError(f"'{char}' is not a token")


def tokenize(s: str) -> list:
    """Convert a source string into a list of tokens."""
    src = Buffer(s)
    tokens = []
    while True:
        token = next_token(src)
        if token is None:
            break
        tokens.append(token)
    return tokens


class _TokenStream:
    """Cursor over a list of tokens used by the parser."""

    def __init__(self, tokens):
        self.tokens = tokens
        self.index = 0

    def peek(self):
        if self.index < len(self.tokens):
            return self.tokens[self.index]
        return None

    def pop(self):
        token = self.peek()
        if token is not None:
            self.index += 1
        return token


def _is_name(token) -> bool:
    return isinstance(token, str) and token != "lambda" and token[0] in IDENT_START


def _expect(ts: _TokenStream, expected: str):
    token = ts.peek()
    if token is None:
        raise SyntaxError("Incomplete expression")
    if token != expected:
        raise SyntaxError(f"Unexpected token '{token}'")
    ts.pop()


def _parse_expr(ts: _TokenStream):
    expr = _parse_primary(ts)
    while ts.peek() == "(":
        ts.pop()
        operands = _parse_operands(ts)
        _expect(ts, ")")
        expr = CallExpr(expr, operands)
    return expr


def _parse_operands(ts: _TokenStream):
    if ts.peek() == ")":
        return []
    operands = [_parse_expr(ts)]
    while ts.peek() == ",":
        ts.pop()
        operands.append(_parse_expr(ts))
    return operands


def _parse_primary(ts: _TokenStream):
    token = ts.peek()
    if token is None:
        raise SyntaxError("Incomplete expression")
    if isinstance(token, (int, float)):
        ts.pop()
        return Literal(token)
    if token == "(":
        ts.pop()
        expr = _parse_expr(ts)
        _expect(ts, ")")
        return expr
    if token == "lambda":
        ts.pop()
        return _parse_lambda_rest(ts)
    if _is_name(token):
        ts.pop()
        return Name(token)
    raise SyntaxError(f"Unexpected token '{token}'")


def _parse_lambda_rest(ts: _TokenStream):
    parameters = []
    if _is_name(ts.peek()):
        parameters.append(ts.pop())
        while ts.peek() == ",":
            ts.pop()
            token = ts.peek()
            if token is None:
                raise SyntaxError("Incomplete expression")
            if not _is_name(token):
                raise SyntaxError(f"Unexpected token '{token}'")
            parameters.append(ts.pop())
    _expect(ts, ":")
    body = _parse_expr(ts)
    return LambdaExpr(parameters, body)


def read(s: str):
    """Tokenize the string and parse exactly one expression."""
    ts = _TokenStream(tokenize(s))
    if ts.peek() is None:
        raise SyntaxError("Incomplete expression")
    expr = _parse_expr(ts)
    if ts.peek() is not None:
        raise SyntaxError(f"Unexpected token '{ts.peek()}'")
    return expr
