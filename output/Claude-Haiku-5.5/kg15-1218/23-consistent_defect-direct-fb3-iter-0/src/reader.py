"""Lexical analysis (tokenize) and syntax analysis (parse) for PyCombinator."""

import re

from src.buffer import Buffer
from src.expr import Literal, Name, CallExpr, LambdaExpr

_DELIMITERS = ("(", ")", ",", ":")
_KEYWORDS = ("lambda",)
_NUMERAL_RE = re.compile(r"-?(?:\d+(?:\.\d*)?|\.\d+)", re.ASCII)


def _is_ident_start(c):
    return c.isascii() and (c.isalpha() or c == "_")


def _is_ident_part(c):
    return c.isascii() and (c.isalnum() or c == "_")


def _is_name(token):
    return isinstance(token, str) and token not in _DELIMITERS and token not in _KEYWORDS


def tokenize(s):
    """Convert a string into a list of tokens.

    Numerals are returned as Python numbers (int or float); every other
    token is returned as a str.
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
        elif _is_ident_start(c):
            j = i + 1
            while j < n and _is_ident_part(s[j]):
                j += 1
            tokens.append(s[i:j])
            i = j
        elif ("0" <= c <= "9") or c in "-.":
            j = i + 1
            while j < n and s[j].isascii() and (s[j].isalnum() or s[j] == "."):
                j += 1
            text = s[i:j]
            if not _NUMERAL_RE.fullmatch(text):
                raise SyntaxError(f"'{text}' is not a numeral")
            tokens.append(float(text) if "." in text else int(text))
            i = j
        else:
            raise SyntaxError(f"'{c}' is not a token")
    return tokens


def next_token(src: Buffer):
    """Consume and return the next token of the buffer."""
    return src.pop()


def _parse_operands(src):
    """Parse call operands after '(' up to and including ')'."""
    operands = []
    if src.current() == ")":
        next_token(src)
        return operands
    while True:
        operands.append(_parse_expr(src))
        token = next_token(src)
        if token == ")":
            return operands
        if token != ",":
            raise SyntaxError(f"Unexpected token '{token}' in argument list")


def _parse_lambda(src):
    """Parse a lambda expression after the 'lambda' keyword."""
    parameters = []
    if src.current() == ":":
        next_token(src)
    else:
        while True:
            token = next_token(src)
            if not _is_name(token):
                raise SyntaxError(f"'{token}' is not a valid parameter name")
            parameters.append(token)
            token = next_token(src)
            if token == ":":
                break
            if token != ",":
                raise SyntaxError(f"Unexpected token '{token}' in parameter list")
    body = _parse_expr(src)
    return LambdaExpr(parameters, body)


def _parse_expr(src):
    """Parse one expression from the buffer."""
    token = next_token(src)
    if isinstance(token, (int, float)):
        expr = Literal(token)
    elif token == "lambda":
        expr = _parse_lambda(src)
    elif token == "(":
        expr = _parse_expr(src)
        closing = next_token(src)
        if closing != ")":
            raise SyntaxError(f"Expected ')' but got '{closing}'")
    elif _is_name(token):
        expr = Name(token)
    else:
        raise SyntaxError(f"Unexpected token '{token}'")

    while src.current() == "(":
        next_token(src)
        expr = CallExpr(expr, _parse_operands(src))
    return expr


def read(s: str):
    """Tokenize the string and parse one expression from it."""
    src = Buffer(tokenize(s))
    if not src.has_more():
        raise SyntaxError("Incomplete expression")
    return _parse_expr(src)
