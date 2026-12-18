"""Lexer and parser for PyCombinator."""

import re

from src.buffer import Buffer
from src.expr import CallExpr, LambdaExpr, Literal, Name

DELIMITERS = ("(", ")", ",", ":")
KEYWORDS = ("lambda",)
_WHITESPACE = " \t\r\n\f\v"
_NUMERAL_PATTERN = re.compile(r"-?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)")


def _is_digit(ch):
    return ch is not None and "0" <= ch <= "9"


def _is_name_start(ch):
    return ch is not None and ("a" <= ch <= "z" or "A" <= ch <= "Z" or ch == "_")


def _is_name_char(ch):
    return _is_name_start(ch) or _is_digit(ch)


def next_token(src: Buffer):
    """Read the next token from the buffer; return None at end of input."""
    while src.current() is not None and src.current() in _WHITESPACE:
        src.pop()
    ch = src.current()
    if ch is None:
        return None
    if ch in DELIMITERS:
        src.pop()
        return ch
    if _is_name_start(ch):
        chars = []
        while _is_name_char(src.current()):
            chars.append(src.pop())
        return "".join(chars)
    if _is_digit(ch) or ch in "-.":
        chars = []
        if ch == "-":
            chars.append(src.pop())
        while src.current() is not None and (
            _is_name_char(src.current()) or src.current() == "."
        ):
            chars.append(src.pop())
        text = "".join(chars)
        if not _NUMERAL_PATTERN.fullmatch(text):
            raise SyntaxError(f"'{text}' is not a numeral")
        if "." in text:
            return float(text)
        return int(text)
    raise SyntaxError(f"'{ch}' is not a token")


def tokenize(s: str) -> list:
    """Split a string into tokens. Numerals become Python numbers."""
    buf = Buffer(s)
    tokens = []
    while True:
        tok = next_token(buf)
        if tok is None:
            break
        tokens.append(tok)
    return tokens


_END = object()


def _is_identifier(tok):
    return isinstance(tok, str) and tok not in DELIMITERS and tok not in KEYWORDS


def _is_numeral(tok):
    return isinstance(tok, (int, float)) and not isinstance(tok, bool)


def _unexpected(tok):
    return SyntaxError(f"Unexpected token '{tok}'")


class _Parser:
    def __init__(self, tokens):
        self.tokens = tokens
        self.pos = 0

    def _peek(self):
        if self.pos < len(self.tokens):
            return self.tokens[self.pos]
        return _END

    def _next(self):
        if self.pos >= len(self.tokens):
            raise SyntaxError("Incomplete expression")
        tok = self.tokens[self.pos]
        self.pos += 1
        return tok

    def _expect(self, delim):
        tok = self._next()
        if tok != delim:
            raise _unexpected(tok)

    def parse_expression(self):
        expr = self._parse_primary()
        while self._peek() == "(":
            self._next()
            operands = []
            if self._peek() == ")":
                self._next()
            else:
                while True:
                    operands.append(self.parse_expression())
                    tok = self._next()
                    if tok == ",":
                        continue
                    if tok == ")":
                        break
                    raise _unexpected(tok)
            expr = CallExpr(expr, operands)
        return expr

    def _parse_primary(self):
        tok = self._next()
        if _is_numeral(tok):
            return Literal(tok)
        if tok == "(":
            expr = self.parse_expression()
            tok2 = self._next()
            if tok2 != ")":
                raise _unexpected(tok2)
            return expr
        if tok == "lambda":
            params = []
            if self._peek() != ":":
                while True:
                    name = self._next()
                    if not _is_identifier(name):
                        raise _unexpected(name)
                    params.append(name)
                    if self._peek() == ",":
                        self._next()
                        continue
                    break
            self._expect(":")
            body = self.parse_expression()
            return LambdaExpr(params, body)
        if _is_identifier(tok):
            return Name(tok)
        raise _unexpected(tok)


def read(s: str):
    """Tokenize the string and parse exactly one expression."""
    tokens = tokenize(s)
    parser = _Parser(tokens)
    expr = parser.parse_expression()
    if parser.pos < len(tokens):
        raise _unexpected(tokens[parser.pos])
    return expr
