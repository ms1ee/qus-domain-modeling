"""Lexical and syntactic analysis for PyCombinator."""

import re

from src.buffer import Buffer
from src.expr import Literal, Name, CallExpr, LambdaExpr

_NUMERAL_PATTERN = re.compile(r"^(?:[0-9]+\.?[0-9]*|\.[0-9]+)(?:[eE][+-]?[0-9]+)?$")
_DIGITS = "0123456789"
_DELIMITERS = ("(", ")", ",", ":")
_OPERATOR_CHARS = "+-*/%"
_KEYWORDS = ("lambda",)
_WHITESPACE = " \t\r\n\f\v"


def _is_name_start(c):
    return c == "_" or ("a" <= c <= "z") or ("A" <= c <= "Z")


def _is_name_char(c):
    return _is_name_start(c) or c in _DIGITS


def _parse_numeral(text):
    if not _NUMERAL_PATTERN.match(text):
        raise SyntaxError(f"'{text}' is not a numeral")
    if any(ch in text for ch in ".eE"):
        return float(text)
    return int(text)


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
        elif c in _DELIMITERS or c in _OPERATOR_CHARS:
            tokens.append(c)
            i += 1
        elif _is_name_start(c):
            j = i + 1
            while j < n and _is_name_char(s[j]):
                j += 1
            tokens.append(s[i:j])
            i = j
        elif c in _DIGITS or c == ".":
            j = i + 1
            while j < n:
                d = s[j]
                if _is_name_char(d) or d == ".":
                    j += 1
                elif d in "+-" and s[j - 1] in "eE":
                    j += 1
                else:
                    break
            tokens.append(_parse_numeral(s[i:j]))
            i = j
        else:
            raise SyntaxError(f"'{c}' is not a token")
    return tokens


def next_token(src: Buffer):
    """Consume and return the next token of the buffer.

    Raises SyntaxError("Incomplete expression") when the buffer is exhausted.
    """
    if src.is_empty():
        raise SyntaxError("Incomplete expression")
    return src.pop()


def _is_identifier(tok):
    return (
        isinstance(tok, str)
        and tok != ""
        and tok not in _DELIMITERS
        and tok not in _KEYWORDS
    )


def _read_expr(src):
    expr = _read_primary(src)
    while src.current() == "(":
        next_token(src)
        operands = _read_args(src)
        expr = CallExpr(expr, operands)
    return expr


def _read_args(src):
    """Read call arguments after the opening parenthesis has been consumed."""
    operands = []
    if src.current() == ")":
        next_token(src)
        return operands
    while True:
        operands.append(_read_expr(src))
        tok = next_token(src)
        if tok == ")":
            return operands
        if tok == ",":
            continue
        raise SyntaxError(f"Expected ',' or ')' but got '{tok}'")


def _read_primary(src):
    tok = next_token(src)
    if isinstance(tok, (int, float)):
        return Literal(tok)
    if tok == "(":
        expr = _read_expr(src)
        closing = next_token(src)
        if closing != ")":
            raise SyntaxError(f"Expected ')' but got '{closing}'")
        return expr
    if tok == "lambda":
        parameters = []
        if src.current() != ":":
            while True:
                name = next_token(src)
                if not _is_identifier(name):
                    raise SyntaxError(f"Invalid parameter name '{name}'")
                parameters.append(name)
                if src.current() == ",":
                    next_token(src)
                    continue
                break
        colon = next_token(src)
        if colon != ":":
            raise SyntaxError(f"Expected ':' but got '{colon}'")
        body = _read_expr(src)
        return LambdaExpr(parameters, body)
    if _is_identifier(tok):
        return Name(tok)
    raise SyntaxError(f"Unexpected token '{tok}'")


def read(s: str):
    """Tokenize the string and parse exactly one expression from it."""
    src = Buffer(tokenize(s))
    if src.is_empty():
        raise SyntaxError("Incomplete expression")
    expr = _read_expr(src)
    if not src.is_empty():
        raise SyntaxError(f"Unexpected token '{src.current()}' after expression")
    return expr
