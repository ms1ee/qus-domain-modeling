"""Lexical analysis (tokenize) and syntax analysis (parsing) for PyCombinator."""

import re
import string

from src.buffer import Buffer
from src.expr import CallExpr, LambdaExpr, Literal, Name

_WHITESPACE = " \t\r\n\f\v"
_DELIMITERS = "(),:"
_DIGITS = "0123456789"
_SIGNS = "+-"
_IDENT_START = string.ascii_letters + "_"
_IDENT_CHARS = string.ascii_letters + string.digits + "_"
_NUMERAL_CHARS = string.ascii_letters + string.digits + "."
_NUMERAL_RE = re.compile(
    r"[+-]?(?:[0-9]+\.?[0-9]*|\.[0-9]+)(?:[eE][+-]?[0-9]+)?"
)
_KEYWORDS = {"lambda"}


def next_token(src: Buffer):
    """Read the next token from a character buffer.

    Skips leading whitespace. Returns the token (a Python number for numerals,
    a str for everything else), or None if the buffer ends after whitespace.
    """
    while not src.exhausted() and src.current() in _WHITESPACE:
        src.pop()
    if src.exhausted():
        return None

    c = src.current()

    if c in _DELIMITERS:
        src.pop()
        return c

    if c in _IDENT_START:
        chars = []
        while not src.exhausted() and src.current() in _IDENT_CHARS:
            chars.append(src.pop())
        return "".join(chars)

    nxt = src.peek()
    starts_numeral = False
    if c in _DIGITS:
        starts_numeral = True
    elif c == "." and nxt is not None and nxt in _DIGITS:
        starts_numeral = True
    elif c in _SIGNS and nxt is not None:
        after = src.peek(2)
        if nxt in _DIGITS or (nxt == "." and after is not None and after in _DIGITS):
            starts_numeral = True

    if starts_numeral:
        chars = []
        while not src.exhausted():
            current = src.current()
            if current in _NUMERAL_CHARS:
                chars.append(src.pop())
            elif current in _SIGNS and chars and chars[-1] in "eE":
                chars.append(src.pop())
            else:
                break
        text = "".join(chars)
        if not _NUMERAL_RE.fullmatch(text):
            raise SyntaxError(f"'{text}' is not a numeral")
        if "." in text or "e" in text or "E" in text:
            return float(text)
        return int(text)

    raise SyntaxError(f"'{c}' is not a token")


def tokenize(s: str) -> list:
    """Convert a string into a list of tokens.

    Numeral tokens are Python numbers; every other token is a str.
    """
    src = Buffer(s)
    tokens = []
    while True:
        token = next_token(src)
        if token is None:
            break
        tokens.append(token)
    return tokens


def _take(src: Buffer):
    """Consume and return the next token, failing if input is exhausted."""
    if src.exhausted():
        raise SyntaxError("Incomplete expression")
    return src.pop()


def _expect(src: Buffer, expected: str):
    token = _take(src)
    if token != expected:
        raise SyntaxError(f"Unexpected token '{token}', expected '{expected}'")


def _is_identifier(token) -> bool:
    return (
        isinstance(token, str)
        and token not in _DELIMITERS
        and token not in _KEYWORDS
    )


def _read_operands(src: Buffer) -> list:
    """Read call operands after '(' has been consumed, including the closing ')'."""
    operands = []
    if src.current() == ")":
        src.pop()
        return operands
    while True:
        operands.append(_read_expr(src))
        token = _take(src)
        if token == ")":
            break
        if token != ",":
            raise SyntaxError(f"Unexpected token '{token}' in argument list")
    return operands


def _read_lambda(src: Buffer) -> LambdaExpr:
    """Read a lambda expression after the 'lambda' keyword has been consumed."""
    parameters = []
    if src.current() == ":":
        src.pop()
    else:
        while True:
            token = _take(src)
            if not _is_identifier(token):
                raise SyntaxError(f"'{token}' is not a valid parameter name")
            parameters.append(token)
            token = _take(src)
            if token == ":":
                break
            if token != ",":
                raise SyntaxError(f"Unexpected token '{token}' in parameter list")
    body = _read_expr(src)
    return LambdaExpr(parameters, body)


def _read_primary(src: Buffer):
    """Read a literal, name, parenthesized expression, or lambda expression."""
    token = _take(src)
    if isinstance(token, (int, float)):
        return Literal(token)
    if token == "(":
        expr = _read_expr(src)
        _expect(src, ")")
        return expr
    if token == "lambda":
        return _read_lambda(src)
    if _is_identifier(token):
        return Name(token)
    raise SyntaxError(f"Unexpected token '{token}'")


def _read_expr(src: Buffer):
    """Read an expression, including any chained call suffixes."""
    expr = _read_primary(src)
    while src.current() == "(":
        src.pop()
        operands = _read_operands(src)
        expr = CallExpr(expr, operands)
    return expr


def read(s: str):
    """Tokenize the string and parse exactly one expression from it."""
    src = Buffer(tokenize(s))
    expr = _read_expr(src)
    if not src.exhausted():
        raise SyntaxError(f"Unexpected token '{src.current()}' after expression")
    return expr
