"""Lexical and syntactic analysis for PyCombinator."""

import re

from src.buffer import Buffer
from src.expr import CallExpr, Expr, LambdaExpr, Literal, Name

_DELIMITERS = ("(", ")", ",", ":")
_KEYWORDS = ("lambda",)
_DIGITS = "0123456789"
_NUMERAL = re.compile(r"-?(?:[0-9]+\.?[0-9]*|\.[0-9]+)")


def _is_digit(ch):
    return ch is not None and ch in _DIGITS


def _is_ident_start(ch):
    return ch is not None and (ch.isalpha() or ch == "_")


def _is_ident_char(ch):
    return ch is not None and (ch.isalnum() or ch == "_")


def next_token(src: Buffer):
    """Read the next token from a character buffer.

    Returns the token (a Python number for numerals, a str otherwise),
    or None if the buffer is exhausted.
    """
    while src.current() is not None and src.current().isspace():
        src.pop()
    c = src.current()
    if c is None:
        return None

    if c in _DELIMITERS:
        return src.pop()

    if _is_ident_start(c):
        chars = []
        while _is_ident_char(src.current()):
            chars.append(src.pop())
        word = "".join(chars)
        return word

    nxt = src.peek(1)
    if _is_digit(c) or c == "." or (c == "-" and (_is_digit(nxt) or nxt == ".")):
        chars = []
        if c == "-":
            chars.append(src.pop())
        while src.current() is not None and (
            src.current().isalnum() or src.current() in "._"
        ):
            chars.append(src.pop())
        text = "".join(chars)
        if not _NUMERAL.fullmatch(text):
            raise SyntaxError(f"'{text}' is not a numeral")
        if "." in text:
            return float(text)
        return int(text)

    src.pop()
    raise SyntaxError(f"'{c}' is not a token")


def tokenize(s: str) -> list:
    """Convert a string into a list of tokens."""
    src = Buffer(s)
    tokens = []
    while True:
        token = next_token(src)
        if token is None:
            break
        tokens.append(token)
    return tokens


# ---------------------------------------------------------------------------
# Parser
# ---------------------------------------------------------------------------

def _is_number(tok):
    return isinstance(tok, (int, float)) and not isinstance(tok, bool)


def _is_identifier(tok):
    return isinstance(tok, str) and tok not in _DELIMITERS and tok not in _KEYWORDS


def _require(src: Buffer):
    tok = src.current()
    if tok is None:
        raise SyntaxError("Incomplete expression")
    return tok


def _pop_required(src: Buffer):
    tok = src.pop()
    if tok is None:
        raise SyntaxError("Incomplete expression")
    return tok


def _expect(src: Buffer, expected):
    tok = _pop_required(src)
    if tok != expected:
        raise SyntaxError(f"Unexpected token '{tok}', expected '{expected}'")


def _parse_expression(src: Buffer) -> Expr:
    tok = _require(src)
    if tok == "lambda":
        src.pop()
        return _parse_lambda(src)
    expr = _parse_primary(src)
    while src.current() == "(":
        src.pop()
        operands = _parse_operands(src)
        expr = CallExpr(expr, operands)
    return expr


def _parse_primary(src: Buffer) -> Expr:
    tok = _pop_required(src)
    if _is_number(tok):
        return Literal(tok)
    if tok == "(":
        expr = _parse_expression(src)
        _expect(src, ")")
        return expr
    if _is_identifier(tok):
        return Name(tok)
    raise SyntaxError(f"Unexpected token '{tok}'")


def _parse_operands(src: Buffer) -> list:
    """Parse call operands after '(' has been consumed, including the closing ')'."""
    operands = []
    if src.current() == ")":
        src.pop()
        return operands
    while True:
        operands.append(_parse_expression(src))
        tok = _pop_required(src)
        if tok == ")":
            return operands
        if tok == ",":
            continue
        raise SyntaxError(f"Unexpected token '{tok}'")


def _parse_lambda(src: Buffer) -> Expr:
    params = []
    if src.current() != ":":
        while True:
            name = _pop_required(src)
            if not _is_identifier(name):
                raise SyntaxError(f"Unexpected token '{name}' in parameter list")
            params.append(name)
            if src.current() == ",":
                src.pop()
                continue
            break
    _expect(src, ":")
    body = _parse_expression(src)
    return LambdaExpr(params, body)


def read(s: str) -> Expr:
    """Tokenize the string and parse exactly one expression from it."""
    tokens = Buffer(tokenize(s))
    expr = _parse_expression(tokens)
    if tokens.has_more():
        raise SyntaxError(f"Unexpected token '{tokens.current()}'")
    return expr
