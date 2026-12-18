"""Lexical analysis (tokenize) and syntax analysis (read) for PyCombinator.

Grammar:
    expression := atom ( '(' [ expression ( ',' expression )* ] ')' )*
    atom       := NUMERAL
                | NAME
                | '(' expression ')'
                | 'lambda' [ NAME ( ',' NAME )* ] ':' expression
"""

import re
import string

from src.buffer import Buffer
from src.expr import CallExpr, LambdaExpr, Literal, Name

WHITESPACE = " \t\r\n\f\v"
DELIMITERS = "(),:"
DIGITS = string.digits
NAME_START = string.ascii_letters + "_"
NAME_CHARS = NAME_START + DIGITS
NUMERAL_CHARS = NAME_CHARS + "."
NUMERAL_PATTERN = re.compile(r"-?([0-9]+\.?[0-9]*|\.[0-9]+)")
KEYWORDS = ("lambda",)


def _take(src, allowed):
    """Consume characters from src while they belong to `allowed`."""
    chars = []
    while src.current() is not None and src.current() in allowed:
        chars.append(src.pop())
    return "".join(chars)


def _make_numeral(text):
    """Convert numeral text into a Python number, or raise SyntaxError."""
    if NUMERAL_PATTERN.fullmatch(text):
        if "." in text:
            return float(text)
        return int(text)
    raise SyntaxError(f"'{text}' is not a numeral")


def next_token(src):
    """Read the next token from a character Buffer.

    Returns a Python number for numerals, a str for every other token,
    or None when the input is exhausted.
    """
    while src.current() is not None and src.current() in WHITESPACE:
        src.pop()
    c = src.current()
    if c is None:
        return None
    if c in DELIMITERS:
        src.pop()
        return c
    if c in NAME_START:
        return _take(src, NAME_CHARS)
    if c in DIGITS or c == "." or c == "-":
        prefix = ""
        if c == "-":
            nxt = src.peek()
            if nxt is None or (nxt not in DIGITS and nxt != "."):
                raise SyntaxError(f"'{c}' is not a token")
            prefix = src.pop()
        text = prefix + _take(src, NUMERAL_CHARS)
        return _make_numeral(text)
    raise SyntaxError(f"'{c}' is not a token")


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


def _is_number(tok):
    return isinstance(tok, (int, float))


def _is_name(tok):
    return isinstance(tok, str) and tok not in ("(", ")", ",", ":") + KEYWORDS


def _next(buf):
    """Consume the next token, raising if the input has ended."""
    if buf.current() is None:
        raise SyntaxError("Incomplete expression")
    return buf.pop()


def _expect(buf, expected):
    tok = _next(buf)
    if tok != expected:
        raise SyntaxError(f"Expected '{expected}' but got '{tok}'")


def _expect_name(buf):
    tok = _next(buf)
    if not _is_name(tok):
        raise SyntaxError(f"Expected a parameter name but got '{tok}'")
    return tok


def _parse_operands(buf):
    """Parse call operands; the opening '(' has already been consumed."""
    operands = []
    if buf.current() == ")":
        buf.pop()
        return operands
    while True:
        operands.append(_parse_expression(buf))
        tok = _next(buf)
        if tok == ")":
            return operands
        if tok != ",":
            raise SyntaxError(f"Expected ',' or ')' but got '{tok}'")


def _parse_lambda(buf):
    """Parse a lambda; the 'lambda' keyword has already been consumed."""
    params = []
    if _is_name(buf.current()):
        params.append(buf.pop())
        while buf.current() == ",":
            buf.pop()
            params.append(_expect_name(buf))
    _expect(buf, ":")
    seen = set()
    for p in params:
        if p in seen:
            raise SyntaxError(f"Duplicate parameter '{p}'")
        seen.add(p)
    body = _parse_expression(buf)
    return LambdaExpr(params, body)


def _parse_expression(buf):
    tok = _next(buf)
    if _is_number(tok):
        expr = Literal(tok)
    elif tok == "(":
        expr = _parse_expression(buf)
        _expect(buf, ")")
    elif tok == "lambda":
        expr = _parse_lambda(buf)
    elif _is_name(tok):
        expr = Name(tok)
    else:
        raise SyntaxError(f"Unexpected token '{tok}'")
    while buf.current() == "(":
        buf.pop()
        expr = CallExpr(expr, _parse_operands(buf))
    return expr


def read(s):
    """Tokenize the string and parse exactly one expression from it."""
    buf = Buffer(tokenize(s))
    expr = _parse_expression(buf)
    if buf.current() is not None:
        raise SyntaxError(f"Unexpected token '{buf.current()}'")
    return expr
