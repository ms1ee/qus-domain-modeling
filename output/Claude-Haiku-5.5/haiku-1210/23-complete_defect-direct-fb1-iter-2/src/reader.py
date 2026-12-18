"""Lexical analysis (tokenize) and syntax analysis (parse) of PyCombinator code."""

import re

from src.buffer import Buffer
from src.expr import CallExpr, LambdaExpr, Literal, Name

DELIMITERS = ("(", ")", ",", ":")
KEYWORDS = ("lambda",)
DIGITS = "0123456789"
NUMERAL_PATTERN = re.compile(r"(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)")
INCOMPLETE = "Incomplete expression"


def _is_identifier_start(c):
    return c == "_" or (c.isascii() and c.isalpha())


def _is_identifier_part(c):
    return _is_identifier_start(c) or c in DIGITS


def _parse_numeral(text):
    if not NUMERAL_PATTERN.fullmatch(text):
        raise SyntaxError(f"'{text}' is not a numeral")
    if "." in text:
        return float(text)
    return int(text)


def _starts_numeral(s, i):
    c = s[i]
    if c in DIGITS:
        return True
    return c == "." and i + 1 < len(s) and s[i + 1] in DIGITS


def tokenize(s):
    """Split s into tokens.

    Numeral tokens are Python numbers; every other token is a str.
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
            j = i
            while j < n and (s[j] in DIGITS or s[j] == "." or _is_identifier_start(s[j])):
                j += 1
            tokens.append(_parse_numeral(s[i:j]))
            i = j
        elif _is_identifier_start(c):
            j = i
            while j < n and _is_identifier_part(s[j]):
                j += 1
            tokens.append(s[i:j])
            i = j
        else:
            raise SyntaxError(f"'{c}' is not a token")
    return tokens


def next_token(src: Buffer):
    """Consume and return the next token of src.

    Raises SyntaxError("Incomplete expression") if no tokens remain.
    """
    if not src.has_more():
        raise SyntaxError(INCOMPLETE)
    return src.pop()


def _peek(src: Buffer):
    if not src.has_more():
        raise SyntaxError(INCOMPLETE)
    return src.current()


def _is_number(token):
    return not isinstance(token, str)


def _is_name(token):
    return (
        isinstance(token, str)
        and token not in DELIMITERS
        and token not in KEYWORDS
        and _is_identifier_start(token[0])
    )


def _parse_expr(src: Buffer):
    token = _peek(src)
    if isinstance(token, str) and token == "lambda":
        return _parse_lambda(src)
    return _parse_call(src)


def _parse_lambda(src: Buffer):
    next_token(src)  # consume 'lambda'
    parameters = []
    token = _peek(src)
    if token != ":":
        while True:
            token = next_token(src)
            if not _is_name(token):
                raise SyntaxError(f"'{token}' is not a parameter name")
            parameters.append(token)
            token = _peek(src)
            if token == ",":
                next_token(src)
                continue
            break
    token = next_token(src)
    if token != ":":
        raise SyntaxError(f"Expected ':' but found '{token}'")
    body = _parse_expr(src)
    return LambdaExpr(parameters, body)


def _parse_call(src: Buffer):
    expr = _parse_atom(src)
    while src.has_more() and src.current() == "(":
        next_token(src)
        operands = _parse_operands(src)
        expr = CallExpr(expr, operands)
    return expr


def _parse_operands(src: Buffer):
    operands = []
    if _peek(src) == ")":
        next_token(src)
        return operands
    while True:
        operands.append(_parse_expr(src))
        token = next_token(src)
        if token == ")":
            return operands
        if token == ",":
            continue
        raise SyntaxError(f"Expected ',' or ')' but found '{token}'")


def _parse_atom(src: Buffer):
    token = next_token(src)
    if _is_number(token):
        return Literal(token)
    if token == "(":
        expr = _parse_expr(src)
        closing = next_token(src)
        if closing != ")":
            raise SyntaxError(f"Expected ')' but found '{closing}'")
        return expr
    if _is_name(token):
        return Name(token)
    raise SyntaxError(f"Unexpected token '{token}'")


def read(s: str):
    """Tokenize s and parse one expression from it.

    Tokens after the first complete expression are not consumed or checked.
    """
    src = Buffer(tokenize(s))
    if not src.has_more():
        raise SyntaxError(INCOMPLETE)
    return _parse_expr(src)
