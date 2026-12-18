"""Lexical and syntactic analysis for PyCombinator."""

import re

from src.buffer import Buffer
from src.expr import CallExpr, LambdaExpr, Literal, Name

DIGITS = "0123456789"
DELIMITERS = ("(", ")", ",", ":")
KEYWORDS = ("lambda", "fn")


def _is_digit(char):
    return char is not None and char in DIGITS


def _is_ident_start(char):
    return char is not None and (char == "_" or (char.isascii() and char.isalpha()))


def _is_ident_char(char):
    return char is not None and (char == "_" or (char.isascii() and char.isalnum()))


def _numeral_start(src):
    """Return True if the current position starts a numeral (sign or digit)."""
    char = src.current()
    if char == "-":
        nxt = src.peek(1)
        return _is_digit(nxt) or (nxt == "." and _is_digit(src.peek(2)))
    if char == ".":
        return _is_digit(src.peek(1))
    return _is_digit(char)


def _read_numeral(src):
    start = src.position
    if src.current() == "-":
        src.pop()
    while src.has_more() and (_is_ident_char(src.current()) or src.current() == "."):
        src.pop()
    text = src.source[start:src.position]
    if re.fullmatch(r"-?[0-9]+", text):
        return int(text)
    if re.fullmatch(r"-?(?:[0-9]+\.[0-9]*|\.[0-9]+)", text):
        return float(text)
    error = SyntaxError(f"'{text}' is not a numeral")
    error.position = start
    raise error


def next_token(src: Buffer):
    """Read the next token from the buffer.

    Returns a Python number for numerals, a str for every other token, or None
    at the end of input. Whitespace is skipped.
    """
    while src.has_more() and src.current().isspace():
        src.pop()
    if not src.has_more():
        return None
    char = src.current()
    if char in DELIMITERS:
        src.pop()
        return char
    if _numeral_start(src):
        return _read_numeral(src)
    if _is_ident_start(char):
        start = src.position
        while src.has_more() and _is_ident_char(src.current()):
            src.pop()
        return src.source[start:src.position]
    error = SyntaxError(f"'{char}' is not a token")
    error.position = src.position
    raise error


def tokenize(s: str) -> list:
    """Split a string into tokens (numbers for numerals, strings otherwise)."""
    src = Buffer(s)
    tokens = []
    while True:
        token = next_token(src)
        if token is None:
            break
        tokens.append(token)
    return tokens


def _is_number(token):
    return isinstance(token, (int, float))


def _is_delim(token, value):
    return isinstance(token, str) and token == value


def _is_keyword(token):
    return isinstance(token, str) and token in KEYWORDS


def _is_identifier(token):
    return (
        isinstance(token, str)
        and token not in DELIMITERS
        and token not in KEYWORDS
    )


def _unexpected(token):
    return SyntaxError(f"Unexpected token '{token}'")


class _Parser:
    """Recursive-descent parser over a token list.

    Grammar:
        expr    := ('lambda' | 'fn') [params] ':' expr | call
        params  := NAME (',' NAME)*
        call    := primary ('(' [expr (',' expr)*] ')')*
        primary := NUMBER | NAME | '(' expr ')'
    """

    def __init__(self, tokens):
        self.tokens = tokens
        self.index = 0

    def peek(self):
        if self.index < len(self.tokens):
            return self.tokens[self.index]
        return None

    def advance(self):
        token = self.peek()
        self.index += 1
        return token

    def has_more(self):
        return self.index < len(self.tokens)

    def expect(self, delim):
        token = self.peek()
        if token is None:
            raise SyntaxError("Incomplete expression")
        if not _is_delim(token, delim):
            raise _unexpected(token)
        self.index += 1

    def expect_name(self):
        token = self.peek()
        if token is None:
            raise SyntaxError("Incomplete expression")
        if not _is_identifier(token):
            raise _unexpected(token)
        self.index += 1
        return token

    def parse_expression(self):
        token = self.peek()
        if token is None:
            raise SyntaxError("Incomplete expression")
        if _is_keyword(token):
            self.advance()
            params = []
            if self.peek() is not None and not _is_delim(self.peek(), ":"):
                params.append(self.expect_name())
                while _is_delim(self.peek(), ","):
                    self.advance()
                    params.append(self.expect_name())
            for index, param in enumerate(params):
                if param in params[:index]:
                    raise SyntaxError(f"Duplicate parameter '{param}'")
            self.expect(":")
            body = self.parse_expression()
            return LambdaExpr(params, body)
        return self.parse_call()

    def parse_call(self):
        expr = self.parse_primary()
        while _is_delim(self.peek(), "("):
            self.advance()
            operands = []
            if _is_delim(self.peek(), ")"):
                self.advance()
            else:
                operands.append(self.parse_expression())
                while _is_delim(self.peek(), ","):
                    self.advance()
                    operands.append(self.parse_expression())
                self.expect(")")
            expr = CallExpr(expr, operands)
        return expr

    def parse_primary(self):
        token = self.peek()
        if token is None:
            raise SyntaxError("Incomplete expression")
        if _is_number(token):
            self.advance()
            return Literal(token)
        if _is_delim(token, "("):
            self.advance()
            expr = self.parse_expression()
            self.expect(")")
            return expr
        if _is_identifier(token):
            self.advance()
            return Name(token)
        raise _unexpected(token)


def read(s: str):
    """Tokenize the string and parse exactly one expression from it."""
    tokens = tokenize(s)
    parser = _Parser(tokens)
    expr = parser.parse_expression()
    if parser.has_more():
        raise _unexpected(parser.peek())
    return expr
