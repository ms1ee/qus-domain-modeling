"""Lexical analysis (tokenize) and syntax analysis (read) for PyCombinator."""

import re

from src.buffer import Buffer
from src.expr import Literal, Name, CallExpr, LambdaExpr

PUNCTUATION = ("(", ")", ",", ":")
LAMBDA_KEYWORDS = ("lambda", "fn")

_NUMERAL_RE = re.compile(r"-?(?:[0-9]+\.?[0-9]*|\.[0-9]+)")


def _is_digit(c):
    return "0" <= c <= "9"


def _is_ident_start(c):
    return ("a" <= c <= "z") or ("A" <= c <= "Z") or c == "_"


def _is_ident_char(c):
    return _is_ident_start(c) or _is_digit(c)


def _syntax_error(message, offset):
    err = SyntaxError(message)
    err.offset = offset
    return err


def tokenize(s):
    """Split a string into tokens.

    Numerals become Python numbers (int or float); every other token is a str.
    """
    tokens = []
    i = 0
    n = len(s)
    while i < n:
        c = s[i]
        if c.isspace():
            i += 1
            continue
        if c in PUNCTUATION:
            tokens.append(c)
            i += 1
            continue
        starts_numeral = (
            _is_digit(c)
            or (c == "-" and i + 1 < n and (_is_digit(s[i + 1]) or s[i + 1] == "."))
            or (c == "." and i + 1 < n and _is_digit(s[i + 1]))
        )
        if starts_numeral:
            j = i + 1
            while j < n and (_is_ident_char(s[j]) or s[j] == "."):
                j += 1
            text = s[i:j]
            if not _NUMERAL_RE.fullmatch(text):
                raise _syntax_error(f"'{text}' is not a numeral", i + 1)
            value = float(text) if "." in text else int(text)
            tokens.append(value)
            i = j
            continue
        if _is_ident_start(c):
            j = i + 1
            while j < n and _is_ident_char(s[j]):
                j += 1
            tokens.append(s[i:j])
            i = j
            continue
        raise _syntax_error(f"'{c}' is not a token", i + 1)
    return tokens


def next_token(src):
    """Consume and return the next token of the buffer, or None at the end."""
    return src.pop()


def _is_name(token):
    return (
        isinstance(token, str)
        and token not in PUNCTUATION
        and token not in LAMBDA_KEYWORDS
    )


def _unexpected(token):
    return SyntaxError(f"Unexpected token '{token}'")


def read(s):
    """Tokenize the string and parse exactly one expression from it."""
    buf = Buffer(tokenize(s))
    if not buf.has_more():
        raise SyntaxError("Incomplete expression")
    expr = _parse_expression(buf)
    if buf.has_more():
        raise _unexpected(buf.current())
    return expr


def _parse_expression(buf):
    expr = _parse_primary(buf)
    while buf.current() == "(":
        buf.pop()
        operands = _parse_operands(buf)
        expr = CallExpr(expr, operands)
    return expr


def _parse_operands(buf):
    """Parse call operands; the opening parenthesis has already been consumed."""
    operands = []
    if buf.current() == ")":
        buf.pop()
        return operands
    while True:
        operands.append(_parse_expression(buf))
        token = buf.pop()
        if token is None:
            raise SyntaxError("Incomplete expression")
        if token == ",":
            continue
        if token == ")":
            return operands
        raise _unexpected(token)


def _parse_primary(buf):
    token = buf.current()
    if token is None:
        raise SyntaxError("Incomplete expression")
    if isinstance(token, (int, float)):
        buf.pop()
        return Literal(token)
    if token in LAMBDA_KEYWORDS:
        buf.pop()
        return _parse_lambda(buf)
    if token == "(":
        buf.pop()
        expr = _parse_expression(buf)
        closing = buf.pop()
        if closing is None:
            raise SyntaxError("Incomplete expression")
        if closing != ")":
            raise _unexpected(closing)
        return expr
    if token in PUNCTUATION:
        raise _unexpected(token)
    buf.pop()
    return Name(token)


def _parse_lambda(buf):
    """Parse 'params: body'; the lambda keyword has already been consumed."""
    parameters = []
    if buf.current() != ":":
        while True:
            token = buf.pop()
            if token is None:
                raise SyntaxError("Incomplete expression")
            if not _is_name(token):
                raise SyntaxError(f"Invalid parameter name '{token}'")
            parameters.append(token)
            following = buf.current()
            if following is None:
                raise SyntaxError("Incomplete expression")
            if following == ",":
                buf.pop()
                continue
            break
    colon = buf.pop()
    if colon is None:
        raise SyntaxError("Incomplete expression")
    if colon != ":":
        raise _unexpected(colon)
    body = _parse_expression(buf)
    return LambdaExpr(parameters, body)
