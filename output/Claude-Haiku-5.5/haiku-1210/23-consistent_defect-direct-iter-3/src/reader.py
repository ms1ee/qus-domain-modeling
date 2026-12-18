"""Lexical analysis (tokenize) and syntax analysis (read) for PyCombinator."""

import re

from src.buffer import Buffer
from src.expr import CallExpr, LambdaExpr, Literal, Name

DELIMITERS = ('(', ')', ',', ':')
KEYWORDS = ('lambda', 'fn')

_INT_RE = re.compile(r'-?[0-9]+')
_FLOAT_RE = re.compile(r'-?[0-9]+\.[0-9]+')


# ---------------------------------------------------------------------------
# Character classification helpers
# ---------------------------------------------------------------------------

def _is_digit(c):
    return c is not None and '0' <= c <= '9'


def _is_name_start(c):
    return c is not None and (c == '_' or (c.isascii() and c.isalpha()))


def _is_name_char(c):
    return c is not None and (c == '_' or (c.isascii() and c.isalnum()))


def _is_numeral_char(c):
    return c is not None and (c == '.' or c == '_' or (c.isascii() and c.isalnum()))


# ---------------------------------------------------------------------------
# Lexer
# ---------------------------------------------------------------------------

def _read_numeral(src):
    """Read a numeral starting at the current position and convert it."""
    chars = []
    if src.current() == '-':
        chars.append(src.pop())
    while _is_numeral_char(src.current()):
        chars.append(src.pop())
    text = ''.join(chars)
    if _INT_RE.fullmatch(text):
        return int(text)
    if _FLOAT_RE.fullmatch(text):
        return float(text)
    raise SyntaxError(f"'{text}' is not a numeral")


def next_token(src: Buffer):
    """Skip whitespace and return the next token from a character buffer.

    Numerals are returned as Python numbers, every other token as str.
    Returns None when the input is exhausted.
    """
    while src.current() is not None and src.current().isspace():
        src.pop()

    c = src.current()
    if c is None:
        return None

    if c in DELIMITERS:
        src.pop()
        return c

    if _is_digit(c) or (c == '-' and _is_digit(src.peek(1))):
        return _read_numeral(src)

    if _is_name_start(c):
        chars = []
        while _is_name_char(src.current()):
            chars.append(src.pop())
        return ''.join(chars)

    raise SyntaxError(f"'{c}' is not a token")


def tokenize(s: str) -> list:
    """Convert a string into a list of tokens."""
    src = Buffer(s)
    tokens = []
    while True:
        tok = next_token(src)
        if tok is None:
            return tokens
        tokens.append(tok)


# ---------------------------------------------------------------------------
# Parser
# ---------------------------------------------------------------------------

def _unexpected(tok):
    return SyntaxError(f"Unexpected token '{tok}'")


def _pop_required(buf):
    tok = buf.pop()
    if tok is None:
        raise SyntaxError("Incomplete expression")
    return tok


def _is_numeral(tok):
    return isinstance(tok, (int, float))


def _is_identifier(tok):
    return isinstance(tok, str) and tok not in DELIMITERS and tok not in KEYWORDS


def _parse_expr(buf):
    expr = _parse_primary(buf)
    # Postfix calls: expr(args...), possibly chained.
    while buf.current() == '(':
        buf.pop()
        expr = CallExpr(expr, _parse_operands(buf))
    return expr


def _parse_operands(buf):
    operands = []
    if buf.current() == ')':
        buf.pop()
        return operands
    while True:
        operands.append(_parse_expr(buf))
        tok = _pop_required(buf)
        if tok == ')':
            return operands
        if tok != ',':
            raise _unexpected(tok)


def _parse_primary(buf):
    tok = _pop_required(buf)
    if _is_numeral(tok):
        return Literal(tok)
    if tok == '(':
        expr = _parse_expr(buf)
        closing = _pop_required(buf)
        if closing != ')':
            raise _unexpected(closing)
        return expr
    if tok in KEYWORDS:
        return _parse_lambda(buf)
    if _is_identifier(tok):
        return Name(tok)
    raise _unexpected(tok)


def _parse_lambda(buf):
    parameters = []
    if buf.current() == ':':
        buf.pop()
    else:
        while True:
            name = _pop_required(buf)
            if not _is_identifier(name):
                raise _unexpected(name)
            if name in parameters:
                raise SyntaxError(f"Duplicate parameter '{name}'")
            parameters.append(name)
            sep = _pop_required(buf)
            if sep == ':':
                break
            if sep != ',':
                raise _unexpected(sep)
    body = _parse_expr(buf)
    return LambdaExpr(parameters, body)


def read(s: str):
    """Tokenize the string and parse exactly one expression from it."""
    tokens = tokenize(s)
    buf = Buffer(tokens)
    expr = _parse_expr(buf)
    if buf.has_next():
        raise _unexpected(buf.current())
    return expr
