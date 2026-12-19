"""Lexical analysis (tokenize) and syntax analysis (parse) for PyCombinator."""

import re

from .buffer import Buffer
from .expr import CallExpr, LambdaExpr, Literal, Name

DELIMITERS = ("(", ")", ",", ":")
KEYWORDS = ("lambda",)

_DIGITS = "0123456789"
_LETTERS = "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ"
_NAME_START = _LETTERS + "_"
_NAME_CHARS = _LETTERS + _DIGITS + "_"
_NUMERAL_CHARS = _LETTERS + _DIGITS + "._"

_NUMERAL_RE = re.compile(
    r"[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?"
)
_PREFIXED_RE = re.compile(r"[+-]?0[xXoObB][0-9a-fA-F]+")


def _parse_numeral(text):
    """Convert numeral text to an int or float, or raise SyntaxError."""
    body = text.lstrip("+-")
    if body[:2].lower() in ("0x", "0o", "0b"):
        if not _PREFIXED_RE.fullmatch(text):
            raise SyntaxError(f"'{text}' is not a numeral")
        try:
            return int(text, 0)
        except ValueError:
            raise SyntaxError(f"'{text}' is not a numeral")
    if not _NUMERAL_RE.fullmatch(text):
        raise SyntaxError(f"'{text}' is not a numeral")
    if "." in text or "e" in text or "E" in text:
        return float(text)
    return int(text)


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
        elif c in DELIMITERS:
            tokens.append(c)
            i += 1
        elif (
            c in _DIGITS
            or (c == "." and i + 1 < n and s[i + 1] in _DIGITS)
            or (c in "+-" and i + 1 < n and (
                s[i + 1] in _DIGITS
                or (s[i + 1] == "." and i + 2 < n and s[i + 2] in _DIGITS)
            ))
        ):
            j = i + 1 if c in "+-" else i
            while j < n and s[j] in _NUMERAL_CHARS:
                j += 1
            tokens.append(_parse_numeral(s[i:j]))
            i = j
        elif c in _NAME_START:
            j = i
            while j < n and s[j] in _NAME_CHARS:
                j += 1
            tokens.append(s[i:j])
            i = j
        else:
            raise SyntaxError(f"'{c}' is not a token")
    return tokens


def next_token(src):
    """Consume and return the next token from the buffer.

    Raises SyntaxError("Incomplete expression") if the input has ended.
    """
    if src.current() is None:
        raise SyntaxError("Incomplete expression")
    return src.pop()


def _is_number(token):
    return isinstance(token, (int, float))


def _is_name(token):
    return (
        isinstance(token, str)
        and token not in DELIMITERS
        and token not in KEYWORDS
        and token != ""
    )


def _read_args(src):
    """Read call arguments after an opening parenthesis has been consumed."""
    args = []
    if src.current() == ")":
        src.pop()
        return args
    while True:
        args.append(read_expr(src))
        token = next_token(src)
        if token == ")":
            return args
        if token != ",":
            raise SyntaxError(f"Expected ',' or ')' but found '{token}'")


def _read_lambda(src):
    """Read a lambda expression after the 'lambda' keyword has been consumed."""
    parameters = []
    if src.current() != ":":
        while True:
            token = next_token(src)
            if not _is_name(token):
                raise SyntaxError(f"'{token}' is not a valid parameter name")
            parameters.append(token)
            if src.current() == ",":
                src.pop()
                continue
            break
    colon = next_token(src)
    if colon != ":":
        raise SyntaxError(f"Expected ':' but found '{colon}'")
    body = read_expr(src)
    return LambdaExpr(parameters, body)


def read_expr(src):
    """Parse one expression from the buffer."""
    token = next_token(src)
    if _is_number(token):
        expr = Literal(token)
    elif token == "(":
        expr = read_expr(src)
        closing = next_token(src)
        if closing != ")":
            raise SyntaxError(f"Expected ')' but found '{closing}'")
    elif token == "lambda":
        return _read_lambda(src)
    elif _is_name(token):
        expr = Name(token)
    else:
        raise SyntaxError(f"Unexpected token '{token}'")

    while src.current() == "(":
        src.pop()
        operands = _read_args(src)
        expr = CallExpr(expr, operands)
    return expr


def read(s):
    """Tokenize the string and parse exactly one expression from it."""
    src = Buffer(tokenize(s))
    expr = read_expr(src)
    if src.has_more():
        raise SyntaxError(f"Unexpected token '{src.current()}'")
    return expr
