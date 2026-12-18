"""Lexical analysis and parsing of PyCombinator source text."""

import re
import string

from src.buffer import Buffer
from src.expr import Literal, Name, CallExpr, LambdaExpr

PUNCTUATION = ("(", ")", ",", ":")
KEYWORD_LAMBDA = "lambda"

_NUMERAL_START = "0123456789.-"
_NUMERAL_CHARS = string.ascii_letters + string.digits + "._-"
_IDENT_START = string.ascii_letters + "_"
_IDENT_CHARS = string.ascii_letters + string.digits + "_"
_NUMERAL_RE = re.compile(r"-?(?:[0-9]+\.?[0-9]*|\.[0-9]+)")


def next_token(src):
    """Read the next token from a character Buffer.

    Returns a Python number for numerals, a str for every other token,
    or None when the input is exhausted. Raises SyntaxError on bad input.
    """
    while src.has_more() and src.current().isspace():
        src.pop()
    if not src.has_more():
        return None
    ch = src.current()
    if ch in PUNCTUATION:
        return src.pop()
    if ch in _IDENT_START:
        chars = []
        while src.has_more() and src.current() in _IDENT_CHARS:
            chars.append(src.pop())
        return "".join(chars)
    if ch in _NUMERAL_START:
        chars = []
        while src.has_more() and src.current() in _NUMERAL_CHARS:
            chars.append(src.pop())
        text = "".join(chars)
        if not _NUMERAL_RE.fullmatch(text):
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
        token = next_token(src)
        if token is None:
            break
        tokens.append(token)
    return tokens


def _is_identifier(tok):
    return isinstance(tok, str) and tok not in PUNCTUATION and tok != KEYWORD_LAMBDA


def _parse_primary(buf):
    tok = buf.current()
    if tok is None:
        raise SyntaxError("Incomplete expression")
    if isinstance(tok, (int, float)):
        buf.pop()
        return Literal(tok)
    if tok == "(":
        buf.pop()
        expr = _parse_expr(buf)
        closing = buf.current()
        if closing is None:
            raise SyntaxError("Incomplete expression")
        if closing != ")":
            raise SyntaxError(f"Unexpected token '{closing}'")
        buf.pop()
        return expr
    if tok == KEYWORD_LAMBDA:
        buf.pop()
        return _parse_lambda(buf)
    if _is_identifier(tok):
        buf.pop()
        return Name(tok)
    raise SyntaxError(f"Unexpected token '{tok}'")


def _parse_lambda(buf):
    params = []
    if buf.current() is None:
        raise SyntaxError("Incomplete expression")
    if buf.current() == ":":
        buf.pop()
    else:
        while True:
            tok = buf.current()
            if tok is None:
                raise SyntaxError("Incomplete expression")
            if not _is_identifier(tok):
                raise SyntaxError(f"Unexpected token '{tok}'")
            buf.pop()
            params.append(tok)
            sep = buf.current()
            if sep is None:
                raise SyntaxError("Incomplete expression")
            if sep == ",":
                buf.pop()
                continue
            if sep == ":":
                buf.pop()
                break
            raise SyntaxError(f"Unexpected token '{sep}'")
    body = _parse_expr(buf)
    return LambdaExpr(params, body)


def _parse_args(buf):
    """Parse call arguments; the opening '(' has already been consumed."""
    args = []
    if buf.current() is None:
        raise SyntaxError("Incomplete expression")
    if buf.current() == ")":
        buf.pop()
        return args
    while True:
        args.append(_parse_expr(buf))
        tok = buf.current()
        if tok is None:
            raise SyntaxError("Incomplete expression")
        if tok == ",":
            buf.pop()
            continue
        if tok == ")":
            buf.pop()
            return args
        raise SyntaxError(f"Unexpected token '{tok}'")


def _parse_expr(buf):
    expr = _parse_primary(buf)
    while buf.current() == "(":
        buf.pop()
        operands = _parse_args(buf)
        expr = CallExpr(expr, operands)
    return expr


def read(s):
    """Tokenize the string and parse exactly one expression from it."""
    tokens = tokenize(s)
    buf = Buffer(tokens)
    if not buf.has_more():
        raise SyntaxError("Incomplete expression")
    expr = _parse_expr(buf)
    if buf.has_more():
        raise SyntaxError(f"Unexpected token '{buf.current()}'")
    return expr
