"""Lexical analysis (tokenize) and syntax analysis (read) for PyCombinator."""

import string

from src.buffer import Buffer
from src.expr import Literal, Name, CallExpr, LambdaExpr

DELIMITERS = ("(", ")", ",", ":")
KEYWORDS = ("lambda",)


def _parse_numeral(text):
    """Convert numeral text into an int or float, or raise SyntaxError."""
    try:
        return int(text)
    except ValueError:
        pass
    try:
        return float(text)
    except ValueError:
        raise SyntaxError("'{}' is not a numeral".format(text))


def tokenize(s):
    """Split a string into tokens.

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
            j = i
            while j < n and (s[j].isalnum() or s[j] == "_"):
                j += 1
            tokens.append(s[i:j])
            i = j
            continue
        if c in string.digits:
            j = i
            while j < n and (s[j].isalnum() or s[j] == "."):
                j += 1
            tokens.append(_parse_numeral(s[i:j]))
            i = j
            continue
        raise SyntaxError("'{}' is not a token".format(c))
    return tokens


def next_token(src: Buffer):
    """Consume and return the next token from the buffer."""
    if not src.has_more():
        raise SyntaxError("Incomplete expression")
    return src.pop()


def _is_identifier(token):
    return (
        isinstance(token, str)
        and token not in DELIMITERS
        and token not in KEYWORDS
        and token.isidentifier()
    )


def _parse_primary(src: Buffer):
    token = next_token(src)
    if isinstance(token, (int, float)):
        return Literal(token)
    if token == "(":
        expr = _parse_expr(src)
        closing = next_token(src)
        if closing != ")":
            raise SyntaxError("Expected ')' but got '{}'".format(closing))
        return expr
    if token == "lambda":
        params = []
        if src.current() != ":":
            while True:
                name = next_token(src)
                if not _is_identifier(name):
                    raise SyntaxError("'{}' is not a valid parameter name".format(name))
                params.append(name)
                if src.has_more() and src.current() == ",":
                    src.pop()
                    continue
                break
        colon = next_token(src)
        if colon != ":":
            raise SyntaxError("Expected ':' in lambda expression but got '{}'".format(colon))
        body = _parse_expr(src)
        return LambdaExpr(params, body)
    if _is_identifier(token):
        return Name(token)
    raise SyntaxError("Unexpected token '{}'".format(token))


def _parse_expr(src: Buffer):
    expr = _parse_primary(src)
    while src.has_more() and src.current() == "(":
        src.pop()
        operands = []
        if src.has_more() and src.current() == ")":
            src.pop()
        else:
            while True:
                operands.append(_parse_expr(src))
                closing = next_token(src)
                if closing == ")":
                    break
                if closing != ",":
                    raise SyntaxError("Unexpected token '{}' in argument list".format(closing))
        expr = CallExpr(expr, operands)
    return expr


def read(s: str):
    """Tokenize the string and parse exactly one expression from it."""
    tokens = tokenize(s)
    src = Buffer(tokens)
    expr = _parse_expr(src)
    if src.has_more():
        raise SyntaxError("Unexpected token '{}' after expression".format(src.current()))
    return expr
