"""Lexical analysis (tokenize) and syntax analysis (parse) for PyCombinator."""

import re

from .buffer import Buffer
from .expr import Literal, Name, CallExpr, LambdaExpr


DELIMITERS = ('(', ')', ',', ':')
KEYWORD_LAMBDA = 'lambda'
NUMERAL_RE = re.compile(r'-?(?:[0-9]+\.[0-9]*|\.[0-9]+|[0-9]+)')


# ---------------------------------------------------------------------------
# Lexer
# ---------------------------------------------------------------------------

def _is_digit(c):
    return c is not None and '0' <= c <= '9'


def _is_ident_start(c):
    return c is not None and (c == '_' or 'a' <= c <= 'z' or 'A' <= c <= 'Z')


def _is_ident_part(c):
    return _is_ident_start(c) or _is_digit(c)


def _read_numeral(src):
    chars = []
    if src.current() == '-':
        chars.append(src.pop())
    while True:
        c = src.current()
        if c is None or not (_is_ident_part(c) or c == '.'):
            break
        chars.append(src.pop())
    text = ''.join(chars)
    if NUMERAL_RE.fullmatch(text) is None:
        raise SyntaxError(f"'{text}' is not a numeral")
    if '.' in text:
        return float(text)
    return int(text)


def next_token(src: Buffer):
    """Read the next token from a character Buffer.

    Skips whitespace and returns None when the input is exhausted.
    Numerals are returned as Python numbers, every other token as str.
    """
    while src.current() is not None and src.current().isspace():
        src.pop()
    c = src.current()
    if c is None:
        return None
    if c in DELIMITERS:
        src.pop()
        return c
    if _is_ident_start(c):
        chars = []
        while _is_ident_part(src.current()):
            chars.append(src.pop())
        return ''.join(chars)
    if _is_digit(c) or c == '.':
        return _read_numeral(src)
    if c == '-':
        nxt = src.peek()
        if _is_digit(nxt) or nxt == '.':
            return _read_numeral(src)
        raise SyntaxError(f"'{c}' is not a token")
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


# ---------------------------------------------------------------------------
# Parser
# ---------------------------------------------------------------------------

def _is(tok, s):
    return isinstance(tok, str) and tok == s


def _is_number(tok):
    return isinstance(tok, (int, float)) and not isinstance(tok, bool)


def _is_name(tok):
    return isinstance(tok, str) and tok != KEYWORD_LAMBDA and tok not in DELIMITERS


def _expect(src, s):
    tok = src.current()
    if tok is None:
        raise SyntaxError("Incomplete expression")
    if not _is(tok, s):
        raise SyntaxError(f"Expected '{s}' but found '{tok}'")
    src.pop()


def _expect_name(src):
    tok = src.current()
    if tok is None:
        raise SyntaxError("Incomplete expression")
    if not _is_name(tok):
        raise SyntaxError(f"Expected a parameter name but found '{tok}'")
    src.pop()
    return tok


def _parse_lambda(src):
    parameters = []
    if not _is(src.current(), ':'):
        while True:
            parameters.append(_expect_name(src))
            if _is(src.current(), ','):
                src.pop()
                continue
            break
    _expect(src, ':')
    body = _parse_expression(src)
    return LambdaExpr(parameters, body)


def _parse_operands(src):
    operands = []
    if _is(src.current(), ')'):
        src.pop()
        return operands
    while True:
        operands.append(_parse_expression(src))
        tok = src.current()
        if tok is None:
            raise SyntaxError("Incomplete expression")
        if _is(tok, ','):
            src.pop()
            continue
        if _is(tok, ')'):
            src.pop()
            return operands
        raise SyntaxError(f"Expected ',' or ')' but found '{tok}'")


def _parse_primary(src):
    tok = src.current()
    if tok is None:
        raise SyntaxError("Incomplete expression")
    if _is_number(tok):
        src.pop()
        return Literal(tok)
    if _is(tok, '('):
        src.pop()
        expr = _parse_expression(src)
        _expect(src, ')')
        return expr
    if _is(tok, KEYWORD_LAMBDA):
        src.pop()
        return _parse_lambda(src)
    if _is_name(tok):
        src.pop()
        return Name(tok)
    raise SyntaxError(f"Unexpected token '{tok}'")


def _parse_expression(src):
    expr = _parse_primary(src)
    while _is(src.current(), '('):
        src.pop()
        expr = CallExpr(expr, _parse_operands(src))
    return expr


def read(s: str):
    """Tokenize the string and parse exactly one expression from it."""
    tokens = tokenize(s)
    if not tokens:
        raise SyntaxError("Incomplete expression")
    src = Buffer(tokens)
    expr = _parse_expression(src)
    if src.current() is not None:
        raise SyntaxError(f"Unexpected token '{src.current()}' after expression")
    return expr
