"""Lexical analysis (tokenize) and syntax analysis (read) for PyCombinator."""

import re
import string

from .buffer import Buffer
from .expr import Literal, Name, CallExpr, LambdaExpr

INCOMPLETE_MESSAGE = "Incomplete expression"

WHITESPACE = frozenset(" \t\n\r\f\v")
DELIMITERS = frozenset("(),:")
DIGITS = "0123456789"
IDENT_START = string.ascii_letters + "_"
IDENT_CHARS = IDENT_START + DIGITS
KEYWORD_LAMBDA = "lambda"

NUMERAL_RE = re.compile(r"-?(?:[0-9]+\.?[0-9]*|\.[0-9]+)")


def _in(char, chars):
    """True if char is not None and is contained in chars."""
    return char is not None and char in chars


def _read_numeral(src):
    """Read a numeral token starting at the cursor and return a Python number."""
    text = ""
    if src.current() == "-":
        text += src.pop()
    while True:
        c = src.current()
        # Absorb any directly attached characters so malformed numerals are
        # reported as a whole, e.g. '1.2.3' or '2x'.
        if _in(c, DIGITS) or c == "." or _in(c, IDENT_CHARS):
            text += src.pop()
        else:
            break
    if not NUMERAL_RE.fullmatch(text):
        raise SyntaxError(f"'{text}' is not a numeral")
    if "." in text:
        return float(text)
    return int(text)


def next_token(src: Buffer):
    """Read the next token from a character Buffer.

    Returns a Python number for numerals, a str for every other token,
    or None when the input is exhausted.
    """
    while _in(src.current(), WHITESPACE):
        src.pop()
    c = src.current()
    if c is None:
        return None
    if c in DELIMITERS:
        src.pop()
        return c
    if _in(c, DIGITS) or c == "-" or c == ".":
        return _read_numeral(src)
    if _in(c, IDENT_START):
        text = ""
        while _in(src.current(), IDENT_CHARS):
            text += src.pop()
        return text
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


def _is_name(tok) -> bool:
    return (
        isinstance(tok, str)
        and tok not in DELIMITERS
        and tok != KEYWORD_LAMBDA
    )


def _expect(src: Buffer, expected: str):
    tok = src.pop()
    if tok is None:
        raise SyntaxError(INCOMPLETE_MESSAGE)
    if tok != expected:
        raise SyntaxError(f"Expected '{expected}' but got '{tok}'")


def _parse_operands(src: Buffer) -> list:
    """Parse call arguments; the opening '(' has already been consumed."""
    operands = []
    if src.current() == ")":
        src.pop()
        return operands
    while True:
        operands.append(_parse(src))
        nxt = src.pop()
        if nxt is None:
            raise SyntaxError(INCOMPLETE_MESSAGE)
        if nxt == ")":
            return operands
        if nxt != ",":
            raise SyntaxError(f"Expected ',' or ')' but got '{nxt}'")


def _parse_lambda(src: Buffer):
    """Parse a lambda expression; the 'lambda' keyword has already been consumed."""
    parameters = []
    if src.current() == ":":
        src.pop()
        return LambdaExpr(parameters, _parse(src))
    while True:
        nxt = src.pop()
        if nxt is None:
            raise SyntaxError(INCOMPLETE_MESSAGE)
        if not _is_name(nxt):
            raise SyntaxError(f"Invalid parameter '{nxt}'")
        parameters.append(nxt)
        nxt = src.pop()
        if nxt is None:
            raise SyntaxError(INCOMPLETE_MESSAGE)
        if nxt == ":":
            break
        if nxt != ",":
            raise SyntaxError(f"Expected ',' or ':' but got '{nxt}'")
    return LambdaExpr(parameters, _parse(src))


def _parse(src: Buffer):
    """Parse one expression from a token Buffer."""
    tok = src.pop()
    if tok is None:
        raise SyntaxError(INCOMPLETE_MESSAGE)
    if isinstance(tok, (int, float)):
        expr = Literal(tok)
    elif tok == KEYWORD_LAMBDA:
        expr = _parse_lambda(src)
    elif tok == "(":
        expr = _parse(src)
        _expect(src, ")")
    elif tok in DELIMITERS:
        raise SyntaxError(f"Unexpected '{tok}'")
    else:
        expr = Name(tok)
    # Call expressions: primary followed by one or more argument lists.
    while src.current() == "(":
        src.pop()
        expr = CallExpr(expr, _parse_operands(src))
    return expr


def read(s: str):
    """Tokenize the string and parse exactly one expression from it."""
    src = Buffer(tokenize(s))
    expr = _parse(src)
    if src.current() is not None:
        raise SyntaxError(f"Unexpected token '{src.current()}'")
    return expr
