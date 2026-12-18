"""Lexical analysis (tokenize) and syntax analysis (parse) for PyCombinator."""

import re
import string

from src.buffer import Buffer
from src.expr import CallExpr, LambdaExpr, Literal, Name

DELIMITERS = "(),:"
KEYWORDS = ("lambda",)

_DIGITS = set(string.digits)
_IDENT_START = set(string.ascii_letters + "_")
_IDENT_CHARS = _IDENT_START | _DIGITS

_INT_RE = re.compile(r"-?[0-9]+")
_FLOAT_RE = re.compile(r"-?(?:[0-9]+\.?[0-9]*|\.[0-9]+)(?:[eE][-+]?[0-9]+)?")


def _starts_numeral(src):
    """Decide whether the current character begins a numeral literal."""
    c = src.current()
    nxt = src.peek(1)
    if c == "-":
        return nxt is not None and (nxt in _DIGITS or nxt == ".")
    if c == ".":
        return nxt is not None and nxt in _DIGITS
    return c in _DIGITS


def _read_numeral(src):
    """Read a maximal numeral run from src and convert it to a Python number."""
    chars = []
    if src.current() == "-":
        chars.append(src.pop())
    while True:
        cur = src.current()
        if cur is None:
            break
        if cur in _IDENT_CHARS or cur == ".":
            chars.append(src.pop())
        elif cur in "+-" and chars and chars[-1] in "eE":
            chars.append(src.pop())
        else:
            break
    text = "".join(chars)
    if _INT_RE.fullmatch(text):
        return int(text)
    if _FLOAT_RE.fullmatch(text):
        return float(text)
    raise SyntaxError(f"'{text}' is not a numeral")


def next_token(src: Buffer):
    """Read the next token from a character Buffer.

    Returns a Python number for numerals, a str for every other token,
    or None when the input is exhausted.
    """
    while src.current() is not None and src.current().isspace():
        src.pop()
    c = src.current()
    if c is None:
        return None
    if c in DELIMITERS:
        src.pop()
        return c
    if c in _IDENT_START:
        chars = []
        while src.current() is not None and src.current() in _IDENT_CHARS:
            chars.append(src.pop())
        return "".join(chars)
    if _starts_numeral(src):
        return _read_numeral(src)
    raise SyntaxError(f"'{c}' is not a token")


def tokenize(s: str) -> list:
    """Convert a string into a list of tokens."""
    src = Buffer(s)
    tokens = []
    while True:
        tok = next_token(src)
        if tok is None:
            break
        tokens.append(tok)
    return tokens


def _is_identifier(tok) -> bool:
    return isinstance(tok, str) and tok not in DELIMITERS and tok not in KEYWORDS


def _unexpected(tok):
    return SyntaxError(f"Unexpected token '{tok}'")


def _parse_expr(buf: Buffer):
    tok = buf.current()
    if tok is None:
        raise SyntaxError("Incomplete expression")
    if tok == "lambda":
        return _parse_lambda(buf)
    expr = _parse_atom(buf)
    while buf.current() == "(":
        buf.pop()
        operands = _parse_args(buf)
        expr = CallExpr(expr, operands)
    return expr


def _parse_atom(buf: Buffer):
    tok = buf.pop()
    if tok is None:
        raise SyntaxError("Incomplete expression")
    if isinstance(tok, (int, float)):
        return Literal(tok)
    if tok == "(":
        expr = _parse_expr(buf)
        cur = buf.current()
        if cur is None:
            raise SyntaxError("Incomplete expression")
        if cur != ")":
            raise _unexpected(cur)
        buf.pop()
        return expr
    if _is_identifier(tok):
        return Name(tok)
    raise _unexpected(tok)


def _parse_args(buf: Buffer):
    """Parse call operands; the opening parenthesis has already been consumed."""
    operands = []
    if buf.current() == ")":
        buf.pop()
        return operands
    while True:
        operands.append(_parse_expr(buf))
        cur = buf.current()
        if cur is None:
            raise SyntaxError("Incomplete expression")
        if cur == ",":
            buf.pop()
            continue
        if cur == ")":
            buf.pop()
            return operands
        raise _unexpected(cur)


def _parse_lambda(buf: Buffer):
    buf.pop()  # consume 'lambda'
    parameters = []
    if buf.current() != ":":
        while True:
            tok = buf.current()
            if tok is None:
                raise SyntaxError("Incomplete expression")
            if not _is_identifier(tok):
                raise _unexpected(tok)
            buf.pop()
            parameters.append(tok)
            if buf.current() == ",":
                buf.pop()
                continue
            break
    cur = buf.current()
    if cur is None:
        raise SyntaxError("Incomplete expression")
    if cur != ":":
        raise _unexpected(cur)
    buf.pop()
    body = _parse_expr(buf)
    return LambdaExpr(parameters, body)


def read(s: str):
    """Tokenize the string and parse exactly one expression from it."""
    tokens = tokenize(s)
    buf = Buffer(tokens)
    expr = _parse_expr(buf)
    if buf.current() is not None:
        raise _unexpected(buf.current())
    return expr
