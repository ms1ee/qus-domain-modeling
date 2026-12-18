"""Lexical analysis (tokenize) and syntax analysis (parsing) for PyCombinator."""

import re

from src.buffer import Buffer
from src.expr import CallExpr, Expr, LambdaExpr, Literal, Name

_DELIMITERS = "(),:"

_INT_RE = re.compile(r"[0-9]+")
_FLOAT_RE = re.compile(r"(?:[0-9]+\.[0-9]*|\.[0-9]+|[0-9]+)(?:[eE][+-]?[0-9]+)?")


def _is_ascii_letter(c):
    return ("a" <= c <= "z") or ("A" <= c <= "Z") or c == "_"


def _is_ascii_alnum(c):
    return _is_ascii_letter(c) or ("0" <= c <= "9")


def _parse_numeral(text):
    """Convert numeral text into a Python int or float; raise SyntaxError if malformed."""
    if _INT_RE.fullmatch(text):
        return int(text)
    if _FLOAT_RE.fullmatch(text):
        return float(text)
    raise SyntaxError(f"'{text}' is not a numeral")


def tokenize(s):
    """Split the input string into tokens.

    Numerals become Python numbers; every other token becomes a str.
    Whitespace is discarded.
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
        elif ("0" <= c <= "9") or c == ".":
            j = i
            while j < n:
                ch = s[j]
                if _is_ascii_alnum(ch) or ch == ".":
                    j += 1
                elif ch in "+-" and j > i and s[j - 1] in "eE":
                    j += 1
                else:
                    break
            tokens.append(_parse_numeral(s[i:j]))
            i = j
        elif _is_ascii_letter(c):
            j = i
            while j < n and _is_ascii_alnum(s[j]):
                j += 1
            tokens.append(s[i:j])
            i = j
        else:
            raise SyntaxError(f"'{c}' is not a token")
    return tokens


def next_token(src: Buffer):
    """Consume and return the next token; raise SyntaxError if input is exhausted."""
    token = src.pop()
    if token is None:
        raise SyntaxError("Incomplete expression")
    return token


def _is_identifier(token):
    return isinstance(token, str) and token.isidentifier() and token != "lambda"


def _read_expr(src: Buffer) -> Expr:
    token = next_token(src)
    if isinstance(token, str) and token == "lambda":
        return _read_lambda(src)
    expr = _read_primary(token, src)
    while src.current() == "(":
        src.pop()
        operands = _read_operands(src)
        expr = CallExpr(expr, operands)
    return expr


def _read_primary(token, src: Buffer) -> Expr:
    if isinstance(token, (int, float)):
        return Literal(token)
    if token == "(":
        inner = _read_expr(src)
        closing = next_token(src)
        if closing != ")":
            raise SyntaxError(f"Expected ')' but got '{closing}'")
        return inner
    if token in (")", ",", ":"):
        raise SyntaxError(f"Unexpected '{token}'")
    return Name(token)


def _read_operands(src: Buffer):
    """Read call operands; the opening '(' has already been consumed."""
    operands = []
    if src.current() == ")":
        src.pop()
        return operands
    while True:
        operands.append(_read_expr(src))
        separator = next_token(src)
        if separator == ")":
            break
        if separator != ",":
            raise SyntaxError(f"Expected ',' or ')' but got '{separator}'")
    return operands


def _read_lambda(src: Buffer) -> Expr:
    parameters = []
    if src.current() != ":":
        while True:
            name = next_token(src)
            if not _is_identifier(name):
                raise SyntaxError(f"'{name}' is not a parameter name")
            parameters.append(name)
            separator = next_token(src)
            if separator == ":":
                break
            if separator != ",":
                raise SyntaxError(
                    f"Expected ',' or ':' in lambda parameters but got '{separator}'"
                )
    else:
        src.pop()
    body = _read_expr(src)
    return LambdaExpr(parameters, body)


def read(s: str) -> Expr:
    """Tokenize the string and parse exactly one expression from it."""
    src = Buffer(tokenize(s))
    if not src.has_more():
        raise SyntaxError("Incomplete expression")
    expr = _read_expr(src)
    if src.has_more():
        raise SyntaxError(f"Unexpected '{src.current()}' after expression")
    return expr
