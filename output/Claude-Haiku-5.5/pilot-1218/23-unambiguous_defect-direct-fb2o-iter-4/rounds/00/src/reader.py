"""Lexer and parser for PyCombinator source code."""

import re
from typing import List, Optional

from src.buffer import Buffer
from src.expr import CallExpr, Expr, LambdaExpr, Literal, Name


DELIMITERS = ("(", ")", ",", ":")
KEYWORDS = ("lambda",)

_DIGITS = "0123456789"
_NUMERAL_RE = re.compile(r"(?:[0-9]+\.?[0-9]*|\.[0-9]+)(?:[eE][+-]?[0-9]+)?")


def _is_name_char(char: Optional[str]) -> bool:
    return char is not None and (char.isalnum() or char == "_")


def _is_digit(char: Optional[str]) -> bool:
    return char is not None and char in _DIGITS


def _read_numeral(src: Buffer):
    """Read a numeral starting at the cursor; malformed numerals raise SyntaxError."""
    chars: List[str] = []
    while True:
        char = src.current()
        if _is_name_char(char) or char == ".":
            chars.append(src.pop())
        elif char in ("+", "-") and chars and chars[-1] in ("e", "E") and _is_digit(src.peek()):
            chars.append(src.pop())
        else:
            break
    text = "".join(chars)
    if not _NUMERAL_RE.fullmatch(text):
        raise SyntaxError(f"'{text}' is not a numeral")
    if any(ch in text for ch in ".eE"):
        return float(text)
    return int(text)


def next_token(src: Buffer):
    """Read the next token from the buffer.

    Returns a Python number for numerals, a str for every other token,
    or None when the input is exhausted. Whitespace is skipped.
    """
    while src.current() is not None and src.current().isspace():
        src.pop()
    char = src.current()
    if char is None:
        return None
    if _is_digit(char) or (char == "." and _is_digit(src.peek())):
        return _read_numeral(src)
    if char.isalpha() or char == "_":
        chars: List[str] = []
        while _is_name_char(src.current()):
            chars.append(src.pop())
        return "".join(chars)
    if char in DELIMITERS:
        return src.pop()
    raise SyntaxError(f"'{char}' is not a token")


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


def _is_number(token) -> bool:
    return isinstance(token, (int, float)) and not isinstance(token, bool)


def _is_name(token) -> bool:
    return isinstance(token, str) and token.isidentifier() and token not in KEYWORDS


class _Parser:
    """Recursive-descent parser over a token list."""

    def __init__(self, tokens: list) -> None:
        self.tokens = tokens
        self.pos = 0

    def _peek(self):
        if self.pos < len(self.tokens):
            return self.tokens[self.pos]
        return None

    def _advance(self):
        if self.pos >= len(self.tokens):
            raise SyntaxError("Incomplete expression")
        token = self.tokens[self.pos]
        self.pos += 1
        return token

    def _expect(self, delimiter: str) -> None:
        token = self._advance()
        if token != delimiter:
            raise SyntaxError(f"Expected '{delimiter}' but got '{token}'")

    def parse_expression(self) -> Expr:
        expr = self._parse_primary()
        while self._peek() == "(":
            self._advance()
            expr = CallExpr(expr, self._parse_operands())
        return expr

    def _parse_primary(self) -> Expr:
        token = self._advance()
        if _is_number(token):
            return Literal(token)
        if token == "lambda":
            return self._parse_lambda()
        if token == "(":
            expr = self.parse_expression()
            self._expect(")")
            return expr
        if _is_name(token):
            return Name(token)
        raise SyntaxError(f"Unexpected token '{token}'")

    def _parse_lambda(self) -> Expr:
        parameters: List[str] = []
        if self._peek() != ":":
            while True:
                token = self._advance()
                if not _is_name(token):
                    raise SyntaxError(f"'{token}' is not a valid parameter name")
                parameters.append(token)
                if self._peek() == ",":
                    self._advance()
                    continue
                break
        self._expect(":")
        body = self.parse_expression()
        return LambdaExpr(parameters, body)

    def _parse_operands(self) -> List[Expr]:
        operands: List[Expr] = []
        if self._peek() == ")":
            self._advance()
            return operands
        while True:
            operands.append(self.parse_expression())
            token = self._advance()
            if token == ")":
                return operands
            if token != ",":
                raise SyntaxError(f"Unexpected token '{token}'")


def read(s: str) -> Expr:
    """Tokenize the source string and parse exactly one expression from it."""
    tokens = tokenize(s)
    if not tokens:
        raise SyntaxError("Incomplete expression")
    parser = _Parser(tokens)
    expr = parser.parse_expression()
    if parser.pos < len(tokens):
        raise SyntaxError(f"Unexpected token '{tokens[parser.pos]}'")
    return expr
