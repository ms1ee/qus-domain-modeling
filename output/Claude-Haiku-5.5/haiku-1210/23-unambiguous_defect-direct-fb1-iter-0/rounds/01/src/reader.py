"""Lexical and syntax analysis for PyCombinator."""

import re

from src.buffer import Buffer
from src.expr import CallExpr, LambdaExpr, Literal, Name

DELIMITERS = ("(", ")", ",", ":")
KEYWORDS = ("lambda",)

_NUMERAL_RE = re.compile(r"(?:[0-9]+\.?[0-9]*|\.[0-9]+)(?:[eE][+-]?[0-9]+)?")


def _is_digit(c):
    return "0" <= c <= "9"


def _is_ident_start(c):
    return c == "_" or (c.isascii() and c.isalpha())


def _is_ident_char(c):
    return c == "_" or (c.isascii() and c.isalnum())


def _starts_numeral(s, i):
    """Return True if a numeral (optionally negative) starts at index i."""
    n = len(s)
    c = s[i]
    if c == "-":
        j = i + 1
    else:
        j = i
    if j >= n:
        return False
    if _is_digit(s[j]):
        return True
    return s[j] == "." and j + 1 < n and _is_digit(s[j + 1])


def tokenize(s):
    """Split s into tokens.

    Numeral tokens are returned as Python int or float; every other token is
    returned as a str.
    """
    tokens = []
    i = 0
    n = len(s)
    while i < n:
        c = s[i]
        if c.isspace():
            i += 1
        elif c in DELIMITERS:
            tokens.append(c)
            i += 1
        elif _starts_numeral(s, i):
            start = i
            i += 1
            while i < n:
                ch = s[i]
                if _is_ident_char(ch) or ch == ".":
                    i += 1
                elif ch in "+-" and s[i - 1] in "eE":
                    i += 1
                else:
                    break
            text = s[start:i]
            body = text[1:] if text.startswith("-") else text
            if not _NUMERAL_RE.fullmatch(body):
                raise SyntaxError(f"'{text}' is not a numeral")
            if "." in body or "e" in body or "E" in body:
                tokens.append(float(text))
            else:
                tokens.append(int(text))
        elif _is_ident_start(c):
            start = i
            i += 1
            while i < n and _is_ident_char(s[i]):
                i += 1
            tokens.append(s[start:i])
        else:
            raise SyntaxError(f"'{c}' is not a token")
    return tokens


def next_token(src: Buffer):
    """Consume and return the next token of src.

    Raises SyntaxError("Incomplete expression") if no tokens remain.
    """
    if src.current() is None:
        raise SyntaxError("Incomplete expression")
    return src.pop()


def _is_numeral(token):
    return isinstance(token, (int, float))


def _is_identifier(token):
    return isinstance(token, str) and token not in DELIMITERS and token not in KEYWORDS


def _unexpected(token):
    return SyntaxError(f"Unexpected token '{token}'")


def _expect(src, closing):
    token = next_token(src)
    if token != closing:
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
    """Parse the parameters, ':' and body of a lambda expression."""
    parameters = []
    if src.current() == ":":
        src.pop()
    else:
        while True:
            token = next_token(src)
            if not _is_identifier(token):
                raise _unexpected(token)
            if token in parameters:
                raise SyntaxError(f"Duplicate parameter '{token}'")
            parameters.append(token)
            token = next_token(src)
            if token == ":":
                break
            if token != ",":
                raise _unexpected(token)
    body = _parse_expr(src)
    return LambdaExpr(parameters, body)


def _parse_expr(src):
    token = next_token(src)
    if _is_numeral(token):
        expr = Literal(token)
    elif token == "lambda":
        expr = _parse_lambda(src)
    elif token == "(":
        expr = _parse_expr(src)
        _expect(src, ")")
    elif _is_identifier(token):
        expr = Name(token)
    else:
        raise _unexpected(token)

    while src.current() == "(":
        src.pop()
        operands = _parse_operands(src)
        expr = CallExpr(expr, operands)
    return expr


def read(s: str):
    """Tokenize s and parse exactly one expression from it."""
    src = Buffer(tokenize(s))
    expr = _parse_expr(src)
    if src.has_more():
        raise _unexpected(src.current())
    return expr
