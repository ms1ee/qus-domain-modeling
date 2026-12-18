"""Lexical analysis (tokenize) and syntax analysis (read) for PyCombinator."""

import re

from src.buffer import Buffer
from src.expr import Literal, Name, CallExpr, LambdaExpr

DELIMITERS = ("(", ")", ",", ":")
LAMBDA_KEYWORDS = ("lambda", "fn")

_DIGITS = "0123456789"
_NUMERAL_RE = re.compile(r"-?(?:[0-9]+\.?[0-9]*|\.[0-9]+)")


def tokenize(s: str) -> list:
    """Split a source string into tokens.

    Numeral tokens are returned as Python numbers (int or float);
    every other token (delimiters, keywords, identifiers) is returned as str.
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
        elif c in _DIGITS or c == "." or (
            c == "-" and i + 1 < n and (s[i + 1] in _DIGITS or s[i + 1] == ".")
        ):
            j = i + 1
            while j < n and (s[j].isalnum() or s[j] in "._"):
                j += 1
            text = s[i:j]
            if not _NUMERAL_RE.fullmatch(text):
                raise SyntaxError(f"'{text}' is not a numeral")
            tokens.append(float(text) if "." in text else int(text))
            i = j
        elif c.isalpha() or c == "_":
            j = i + 1
            while j < n and (s[j].isalnum() or s[j] == "_"):
                j += 1
            tokens.append(s[i:j])
            i = j
        else:
            raise SyntaxError(f"'{c}' is not a token")
    return tokens


def next_token(src: Buffer):
    """Consume and return the next token from the buffer."""
    if not src.has_more():
        raise SyntaxError("Incomplete expression")
    return src.pop()


def _is_name(tok) -> bool:
    return isinstance(tok, str) and tok not in DELIMITERS and tok not in LAMBDA_KEYWORDS


def _read_expr(src: Buffer):
    expr = _read_primary(src)
    # Postfix call expressions: operator(operand, ...)
    while src.has_more() and src.current() == "(":
        next_token(src)  # consume '('
        operands = []
        if src.has_more() and src.current() == ")":
            next_token(src)
        else:
            while True:
                operands.append(_read_expr(src))
                tok = next_token(src)
                if tok == ")":
                    break
                if tok != ",":
                    raise SyntaxError(f"Expected ',' or ')' but got '{tok}'")
        expr = CallExpr(expr, operands)
    return expr


def _read_primary(src: Buffer):
    tok = next_token(src)
    if isinstance(tok, (int, float)):
        return Literal(tok)
    if tok == "(":
        expr = _read_expr(src)
        close = next_token(src)
        if close != ")":
            raise SyntaxError(f"Expected ')' but got '{close}'")
        return expr
    if tok in LAMBDA_KEYWORDS:
        return _read_lambda(src)
    if _is_name(tok):
        return Name(tok)
    raise SyntaxError(f"Unexpected '{tok}'")


def _read_lambda(src: Buffer):
    parameters = []
    tok = next_token(src)
    if tok == ":":
        return LambdaExpr(parameters, _read_expr(src))
    while True:
        if not _is_name(tok):
            raise SyntaxError(f"'{tok}' is not a parameter name")
        parameters.append(tok)
        tok = next_token(src)
        if tok == ":":
            break
        if tok != ",":
            raise SyntaxError(f"Expected ',' or ':' but got '{tok}'")
        tok = next_token(src)
    body = _read_expr(src)
    return LambdaExpr(parameters, body)


def read(s: str):
    """Tokenize the string and parse exactly one expression from it."""
    src = Buffer(tokenize(s))
    expr = _read_expr(src)
    if src.has_more():
        raise SyntaxError(f"Unexpected '{src.current()}' after expression")
    return expr
