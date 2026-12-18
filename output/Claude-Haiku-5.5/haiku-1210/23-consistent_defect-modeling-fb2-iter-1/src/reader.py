"""Lexer and parser for PyCombinator.

Tokens are represented as follows:
  * numerals are Python numbers (int or float),
  * every other token (delimiters, the keyword ``lambda``, identifiers)
    is a Python string.
"""

import re

from src.buffer import Buffer
from src.expr import CallExpr, Expr, LambdaExpr, Literal, Name

DELIMITERS = {"(", ")", ",", ":"}
KEYWORDS = {"lambda"}
NUMERAL_PATTERN = re.compile(r"-?[0-9]+(\.[0-9]+)?")


def _is_ident_start(char) -> bool:
    return char is not None and (
        ("a" <= char <= "z") or ("A" <= char <= "Z") or char == "_"
    )


def _is_digit(char) -> bool:
    return char is not None and "0" <= char <= "9"


def _is_ident_part(char) -> bool:
    return _is_ident_start(char) or _is_digit(char)


def _skip_whitespace(src: Buffer) -> None:
    while src.has_more() and src.current().isspace():
        src.advance()


def next_token(src: Buffer):
    """Read the next token from the buffer.

    Returns a Python number for numerals, a string for every other token,
    or None when the buffer is exhausted.
    Raises SyntaxError for characters or numerals that are malformed.
    """
    _skip_whitespace(src)
    char = src.current()
    if char is None:
        return None

    if char in DELIMITERS:
        src.advance()
        return char

    if _is_ident_start(char):
        chars = []
        while _is_ident_part(src.current()):
            chars.append(src.advance())
        return "".join(chars)

    if _is_digit(char) or (char == "-" and _is_digit(src.peek())):
        chars = [src.advance()]
        while src.current() is not None and (
            _is_ident_part(src.current()) or src.current() == "."
        ):
            chars.append(src.advance())
        text = "".join(chars)
        if not NUMERAL_PATTERN.fullmatch(text):
            raise SyntaxError(f"'{text}' is not a numeral")
        if "." in text:
            return float(text)
        return int(text)

    raise SyntaxError(f"'{char}' is not a token")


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


class _TokenStream:
    """Simple cursor over a token list used by the parser."""

    def __init__(self, tokens: list):
        self.tokens = tokens
        self.index = 0

    def at_end(self) -> bool:
        return self.index >= len(self.tokens)

    def peek_is(self, symbol) -> bool:
        if self.at_end():
            return False
        token = self.tokens[self.index]
        return isinstance(token, str) and token == symbol

    def next(self):
        if self.at_end():
            raise SyntaxError("Incomplete expression")
        token = self.tokens[self.index]
        self.index += 1
        return token

    def expect(self, symbol: str) -> None:
        token = self.next()
        if not (isinstance(token, str) and token == symbol):
            raise SyntaxError(f"Unexpected token '{token}'")


def _is_identifier(token) -> bool:
    return (
        isinstance(token, str)
        and token not in DELIMITERS
        and token not in KEYWORDS
    )


def _expect_identifier(stream: _TokenStream) -> str:
    token = stream.next()
    if not _is_identifier(token):
        raise SyntaxError(f"Unexpected token '{token}'")
    return token


def _parse_primary(stream: _TokenStream) -> Expr:
    token = stream.next()

    if isinstance(token, (int, float)) and not isinstance(token, bool):
        return Literal(token)

    if token == "(":
        expr = _parse_expression(stream)
        stream.expect(")")
        return expr

    if token == "lambda":
        parameters = []
        if not stream.peek_is(":"):
            parameters.append(_expect_identifier(stream))
            while stream.peek_is(","):
                stream.next()
                parameters.append(_expect_identifier(stream))
        stream.expect(":")
        body = _parse_expression(stream)
        return LambdaExpr(parameters, body)

    if _is_identifier(token):
        return Name(token)

    raise SyntaxError(f"Unexpected token '{token}'")


def _parse_expression(stream: _TokenStream) -> Expr:
    expr = _parse_primary(stream)
    while stream.peek_is("("):
        stream.next()
        operands = []
        if not stream.peek_is(")"):
            operands.append(_parse_expression(stream))
            while stream.peek_is(","):
                stream.next()
                operands.append(_parse_expression(stream))
        stream.expect(")")
        expr = CallExpr(expr, operands)
    return expr


def read(s: str) -> Expr:
    """Tokenize the string and parse exactly one expression from it."""
    tokens = tokenize(s)
    stream = _TokenStream(tokens)
    expr = _parse_expression(stream)
    if not stream.at_end():
        raise SyntaxError(f"Unexpected token '{tokens[stream.index]}'")
    return expr
