"""Lexical analysis (tokenize) and syntax analysis (read) for PyCombinator."""

import re

from src.buffer import Buffer
from src.expr import Literal, Name, CallExpr, LambdaExpr

DELIMITERS = ("(", ")", ",", ":")
KEYWORDS = ("lambda",)
DIGITS = "0123456789"
NUMERAL_PATTERN = re.compile(r"-?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)")


def _is_digit(ch):
    return ch is not None and ch in DIGITS


def _is_ident_start(ch):
    return ch.isalpha() or ch == "_"


def _is_ident_char(ch):
    return ch.isalnum() or ch == "_"


def next_token(src):
    """Read the next token from a character Buffer.

    Returns an int/float for numerals, a str for every other token, or None
    when the input is exhausted. Whitespace is skipped.
    """
    while src.current() is not None and src.current().isspace():
        src.pop()
    ch = src.current()
    if ch is None:
        return None

    if ch in DELIMITERS:
        src.pop()
        return ch

    if _is_ident_start(ch):
        chars = []
        while src.current() is not None and _is_ident_char(src.current()):
            chars.append(src.pop())
        return "".join(chars)

    nxt = src.peek()
    starts_numeral = _is_digit(ch) or (
        (ch == "-" and (_is_digit(nxt) or nxt == "."))
        or (ch == "." and _is_digit(nxt))
    )
    if starts_numeral:
        # The first character (digit, '-' or '.') must always be consumed.
        chars = [src.pop()]
        while src.current() is not None and (
            src.current().isalnum() or src.current() in "._"
        ):
            chars.append(src.pop())
        text = "".join(chars)
        if NUMERAL_PATTERN.fullmatch(text) is None:
            raise SyntaxError(f"'{text}' is not a numeral")
        if "." in text:
            return float(text)
        return int(text)

    raise SyntaxError(f"'{ch}' is not a token")


def tokenize(s):
    """Convert a string into a list of tokens."""
    src = Buffer(s)
    tokens = []
    while True:
        tok = next_token(src)
        if tok is None:
            return tokens
        tokens.append(tok)


def _require(buf):
    tok = buf.pop()
    if tok is None:
        raise SyntaxError("Incomplete expression")
    return tok


def _unexpected(tok):
    return SyntaxError(f"Unexpected token '{tok}'")


def _is_name(tok):
    return (
        isinstance(tok, str)
        and tok not in DELIMITERS
        and tok not in KEYWORDS
        and (tok[0].isalpha() or tok[0] == "_")
    )


def _parse_expr(buf):
    expr = _parse_atom(buf)
    while buf.current() == "(":
        buf.pop()
        operands = []
        if buf.current() == ")":
            buf.pop()
        else:
            while True:
                operands.append(_parse_expr(buf))
                tok = _require(buf)
                if tok == ")":
                    break
                if tok != ",":
                    raise _unexpected(tok)
        expr = CallExpr(expr, operands)
    return expr


def _parse_atom(buf):
    tok = buf.current()
    if tok is None:
        raise SyntaxError("Incomplete expression")
    if isinstance(tok, (int, float)):
        buf.pop()
        return Literal(tok)
    if tok == "(":
        buf.pop()
        expr = _parse_expr(buf)
        closing = _require(buf)
        if closing != ")":
            raise SyntaxError(f"Expected ')' but found '{closing}'")
        return expr
    if tok == "lambda":
        buf.pop()
        return _parse_lambda(buf)
    if _is_name(tok):
        buf.pop()
        return Name(tok)
    raise _unexpected(tok)


def _parse_lambda(buf):
    params = []
    if buf.current() == ":":
        buf.pop()
    else:
        while True:
            name = _require(buf)
            if not _is_name(name):
                raise SyntaxError(f"'{name}' is not a valid parameter name")
            if name in params:
                raise SyntaxError(f"Duplicate parameter '{name}'")
            params.append(name)
            sep = _require(buf)
            if sep == ":":
                break
            if sep != ",":
                raise SyntaxError(f"Expected ',' or ':' but found '{sep}'")
    body = _parse_expr(buf)
    return LambdaExpr(params, body)


def read(s):
    """Tokenize the string and parse exactly one expression from it."""
    buf = Buffer(tokenize(s))
    expr = _parse_expr(buf)
    if buf.current() is not None:
        raise _unexpected(buf.current())
    return expr
