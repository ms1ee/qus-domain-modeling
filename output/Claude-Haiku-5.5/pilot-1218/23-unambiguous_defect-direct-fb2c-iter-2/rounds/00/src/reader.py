"""Lexical analysis (tokenize) and syntax analysis (parse) for PyCombinator."""

import re

from src.buffer import Buffer
from src.expr import CallExpr, LambdaExpr, Literal, Name

INCOMPLETE = "Incomplete expression"

_DIGITS = "0123456789"
_LETTERS = "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ"
_IDENT_START = _LETTERS + "_"
_IDENT_CHARS = _LETTERS + _DIGITS + "_"
_WORD_CHARS = _LETTERS + _DIGITS + "_."
_DELIMITERS = "(),:"

_NUMERAL_RE = re.compile(r"\d+(\.\d*)?|\.\d+")
_IDENT_RE = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")
_RESERVED = {"lambda"}


def _to_number(word):
    """Convert a validated numeral string to a Python int or float."""
    if "." in word:
        return float(word)
    return int(word)


def tokenize(s):
    """Split a source string into tokens.

    Numerals become Python int/float values; every other token is a str.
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
        if c in _IDENT_START:
            j = i
            while j < n and s[j] in _IDENT_CHARS:
                j += 1
            tokens.append(s[i:j])
            i = j
            continue
        if c in _DIGITS or c == ".":
            j = i
            while j < n and s[j] in _WORD_CHARS:
                j += 1
            word = s[i:j]
            if not _NUMERAL_RE.fullmatch(word):
                raise SyntaxError(f"'{word}' is not a numeral")
            tokens.append(_to_number(word))
            i = j
            continue
        raise SyntaxError(f"'{c}' is not a token")
    return tokens


def next_token(src: Buffer):
    """Consume and return the next token of the buffer.

    Raises SyntaxError("Incomplete expression") if the input has ended.
    """
    if not src.has_more():
        raise SyntaxError(INCOMPLETE)
    return src.pop()


def _is_number(token):
    return isinstance(token, (int, float)) and not isinstance(token, bool)


def _is_identifier(token):
    return (
        isinstance(token, str)
        and token not in _RESERVED
        and _IDENT_RE.fullmatch(token) is not None
    )


def _unexpected(token):
    return SyntaxError(f"Unexpected token '{token}'")


def _expect(src, expected):
    token = src.current()
    if token is None:
        raise SyntaxError(INCOMPLETE)
    if token != expected:
        raise SyntaxError(f"Unexpected token '{token}', expected '{expected}'")
    src.pop()


def _read_expr(src):
    """expr := 'lambda' params ':' expr | atom ( '(' operands ')' )*"""
    if src.current() == "lambda":
        next_token(src)
        return _read_lambda(src)
    expr = _read_atom(src)
    while src.current() == "(":
        next_token(src)
        operands = _read_operands(src)
        expr = CallExpr(expr, operands)
    return expr


def _read_atom(src):
    """atom := numeral | identifier | '(' expr ')'"""
    token = next_token(src)
    if _is_number(token):
        return Literal(token)
    if token == "(":
        expr = _read_expr(src)
        _expect(src, ")")
        return expr
    if _is_identifier(token):
        return Name(token)
    raise _unexpected(token)


def _read_operands(src):
    """Read call operands after '(' up to and including the matching ')'."""
    operands = []
    if src.current() == ")":
        next_token(src)
        return operands
    while True:
        operands.append(_read_expr(src))
        token = src.current()
        if token is None:
            raise SyntaxError(INCOMPLETE)
        if token == ",":
            src.pop()
            continue
        if token == ")":
            src.pop()
            return operands
        raise _unexpected(token)


def _read_lambda(src):
    """Read 'params ':' expr' after the 'lambda' keyword."""
    params = []
    if src.current() != ":":
        while True:
            token = next_token(src)
            if not _is_identifier(token):
                raise SyntaxError(
                    f"Unexpected token '{token}', expected a parameter name"
                )
            if token in params:
                raise SyntaxError(f"Duplicate parameter '{token}'")
            params.append(token)
            if src.current() == ",":
                src.pop()
                continue
            break
    _expect(src, ":")
    body = _read_expr(src)
    return LambdaExpr(params, body)


def read(s: str):
    """Tokenize the string and parse exactly one expression from it."""
    tokens = tokenize(s)
    src = Buffer(tokens)
    expr = _read_expr(src)
    if src.has_more():
        raise _unexpected(src.current())
    return expr
