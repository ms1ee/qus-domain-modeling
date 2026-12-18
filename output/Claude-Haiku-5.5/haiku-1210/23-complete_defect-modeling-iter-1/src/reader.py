"""Lexer and parser for PyCombinator.

tokenize(s) turns a string into a list of tokens: numerals become Python
numbers, every other token becomes a str.  read(s) tokenizes the string and
parses exactly one expression from it.
"""

import re

from src.buffer import Buffer
from src.expr import Literal, Name, CallExpr, LambdaExpr

PUNCTUATION = "(),:"
KEYWORD_LAMBDA = "lambda"
NUMERAL_PATTERN = re.compile(r"\d+(\.\d*)?|\.\d+")


# ---------------------------------------------------------------------------
# Errors
# ---------------------------------------------------------------------------

def _syntax_error(message: str, offset=None) -> SyntaxError:
    error = SyntaxError(message)
    if offset is not None:
        # offset is 1-based, as in Python's SyntaxError convention.
        error.offset = offset
    return error


def _incomplete() -> SyntaxError:
    return _syntax_error("Incomplete expression")


def _unexpected(token) -> SyntaxError:
    return _syntax_error(f"Unexpected token '{token}'")


# ---------------------------------------------------------------------------
# Lexer
# ---------------------------------------------------------------------------

def _is_name_start(char: str) -> bool:
    return char.isascii() and (char.isalpha() or char == "_")


def _is_name_part(char: str) -> bool:
    return char.isascii() and (char.isalnum() or char == "_")


def _is_digit_start(char: str) -> bool:
    return char in "0123456789" or char == "."


def next_token(src: Buffer):
    """Read the next token from src.

    Skips whitespace first. Returns None when the input is exhausted.
    Returns a number for numerals and a str for every other token.
    """
    while src.current() is not None and src.current().isspace():
        src.pop()

    char = src.current()
    if char is None:
        return None

    start = src.position

    if char in PUNCTUATION:
        src.pop()
        return char

    if _is_digit_start(char):
        chars = []
        while src.current() is not None and (
            (src.current().isascii() and src.current().isalnum())
            or src.current() == "."
        ):
            chars.append(src.pop())
        text = "".join(chars)
        if not NUMERAL_PATTERN.fullmatch(text):
            raise _syntax_error(f"'{text}' is not a numeral", start + 1)
        if "." in text:
            return float(text)
        return int(text)

    if _is_name_start(char):
        chars = []
        while src.current() is not None and _is_name_part(src.current()):
            chars.append(src.pop())
        return "".join(chars)

    raise _syntax_error(f"'{char}' is not a token", start + 1)


def tokenize(s: str) -> list:
    """Convert a source string into a list of tokens."""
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

class _TokenStream:
    """A cursor over a list of tokens."""

    def __init__(self, tokens: list):
        self.tokens = tokens
        self.index = 0

    def current(self):
        if self.index < len(self.tokens):
            return self.tokens[self.index]
        return None

    def pop(self):
        token = self.current()
        if token is not None:
            self.index += 1
        return token


def _is_number(token) -> bool:
    return isinstance(token, (int, float)) and not isinstance(token, bool)


def _is_name(token) -> bool:
    return (
        isinstance(token, str)
        and token != KEYWORD_LAMBDA
        and len(token) > 0
        and _is_name_start(token[0])
    )


def _expect(stream: _TokenStream, expected: str) -> None:
    token = stream.pop()
    if token is None:
        raise _incomplete()
    if token != expected:
        raise _syntax_error(f"Expected '{expected}' but got '{token}'")


def _parse_operands(stream: _TokenStream) -> list:
    """Parse call operands after the opening parenthesis, through the ')'."""
    operands = []
    if stream.current() == ")":
        stream.pop()
        return operands
    while True:
        operands.append(_parse_expr(stream))
        token = stream.pop()
        if token is None:
            raise _incomplete()
        if token == ")":
            return operands
        if token == ",":
            continue
        raise _unexpected(token)


def _parse_lambda(stream: _TokenStream) -> LambdaExpr:
    """Parse 'lambda [params]: body' after the 'lambda' keyword."""
    parameters = []
    if stream.current() != ":":
        while True:
            token = stream.pop()
            if token is None:
                raise _incomplete()
            if not _is_name(token):
                raise _unexpected(token)
            parameters.append(token)
            if stream.current() == ",":
                stream.pop()
                continue
            break
    _expect(stream, ":")
    body = _parse_expr(stream)
    return LambdaExpr(parameters, body)


def _parse_expr(stream: _TokenStream):
    token = stream.pop()
    if token is None:
        raise _incomplete()

    if isinstance(token, str) and token == KEYWORD_LAMBDA:
        expr = _parse_lambda(stream)
    elif token == "(":
        expr = _parse_expr(stream)
        _expect(stream, ")")
    elif _is_number(token):
        expr = Literal(token)
    elif _is_name(token):
        expr = Name(token)
    else:
        raise _unexpected(token)

    # Call expressions: any primary expression may be followed by (...).
    while stream.current() == "(":
        stream.pop()
        operands = _parse_operands(stream)
        expr = CallExpr(expr, operands)

    return expr


def read(s: str):
    """Tokenize s and parse exactly one expression from it."""
    stream = _TokenStream(tokenize(s))
    if stream.current() is None:
        raise _incomplete()
    expr = _parse_expr(stream)
    if stream.current() is not None:
        raise _unexpected(stream.current())
    return expr
