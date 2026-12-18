"""Lexer and parser for PyCombinator."""

from src.buffer import Buffer
from src.expr import Literal, Name, CallExpr, LambdaExpr

DELIMITERS = ("(", ")", ",", ":")
KEYWORDS = ("lambda",)
RESERVED = DELIMITERS + KEYWORDS
INCOMPLETE = "Incomplete expression"


def _is_digit(c):
    return "0" <= c <= "9"


def tokenize(s):
    """Split source text into tokens.

    Numeral tokens are returned as Python int or float; every other token
    is returned as a str.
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
        if _is_digit(c) or (c == "." and i + 1 < n and _is_digit(s[i + 1])):
            j = i
            while j < n:
                ch = s[j]
                if ch.isalnum() or ch == ".":
                    j += 1
                elif ch in "+-" and j > i and s[j - 1] in "eE":
                    j += 1
                else:
                    break
            text = s[i:j]
            try:
                tokens.append(int(text))
            except ValueError:
                try:
                    tokens.append(float(text))
                except ValueError:
                    raise SyntaxError(f"'{text}' is not a numeral") from None
            i = j
            continue
        if c.isalpha() or c == "_":
            j = i
            while j < n and (s[j].isalnum() or s[j] == "_"):
                j += 1
            tokens.append(s[i:j])
            i = j
            continue
        raise SyntaxError(f"'{c}' is not a token")
    return tokens


def next_token(src: Buffer):
    """Consume and return the next token of the buffer."""
    return src.pop()


def _is_number(token):
    return isinstance(token, (int, float))


def _is_name(token):
    return isinstance(token, str) and token not in RESERVED


def _expect_name(src):
    token = next_token(src)
    if not _is_name(token):
        raise SyntaxError(f"Unexpected token '{token}'")
    return token


def _read_lambda(src):
    params = []
    if src.current() != ":":
        params.append(_expect_name(src))
        while src.current() == ",":
            next_token(src)
            params.append(_expect_name(src))
    colon = next_token(src)
    if colon != ":":
        raise SyntaxError(f"Unexpected token '{colon}'")
    if len(set(params)) != len(params):
        raise SyntaxError("Duplicate parameter name")
    body = _read_expr(src)
    return LambdaExpr(params, body)


def _read_primary(src):
    token = next_token(src)
    if _is_number(token):
        return Literal(token)
    if token == "(":
        expr = _read_expr(src)
        close = next_token(src)
        if close != ")":
            raise SyntaxError(f"Unexpected token '{close}'")
        return expr
    if token == "lambda":
        return _read_lambda(src)
    if _is_name(token):
        return Name(token)
    raise SyntaxError(f"Unexpected token '{token}'")


def _read_expr(src):
    expr = _read_primary(src)
    while src.current() == "(":
        next_token(src)
        operands = []
        if src.current() == ")":
            next_token(src)
        else:
            while True:
                operands.append(_read_expr(src))
                token = next_token(src)
                if token == ")":
                    break
                if token != ",":
                    raise SyntaxError(f"Unexpected token '{token}'")
        expr = CallExpr(expr, operands)
    return expr


def read(s: str):
    """Tokenize the string and parse exactly one expression from it."""
    src = Buffer(tokenize(s))
    expr = _read_expr(src)
    if src.has_more():
        raise SyntaxError(f"Unexpected token '{src.current()}'")
    return expr
