"""Lexical analyzer and parser for PyCombinator.

Turns source text into tokens, then into expression trees (src.expr).
"""

import re

from src.buffer import Buffer
from src.expr import CallExpr, Expr, LambdaExpr, Literal, Name

WHITESPACE = " \t\r\n\f\v"
DELIMITERS = "(),:"
DIGITS = "0123456789"
NUMERAL_CHARS = "0123456789abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ_."
IDENT_START = "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ_"
IDENT_CHARS = "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_"

_IDENT_RE = re.compile(r"[A-Za-z_][A-Za-z0-9_]*\Z")


def _starts_numeral(src: Buffer) -> bool:
    c = src.peek()
    nxt = src.peek_next()
    if c in DIGITS:
        return True
    if c == ".":
        return nxt is not None and nxt in DIGITS
    if c == "-":
        return nxt is not None and (nxt in DIGITS or nxt == ".")
    return False


def _read_numeral(src: Buffer):
    start = src.index
    if src.peek() == "-":
        src.advance()
    while src.has_more() and src.peek() in NUMERAL_CHARS:
        src.advance()
    text = src.source[start:src.index]
    if "_" in text:
        raise SyntaxError(f"'{text}' is not a numeral")
    try:
        return int(text)
    except ValueError:
        pass
    try:
        return float(text)
    except ValueError:
        raise SyntaxError(f"'{text}' is not a numeral")


def _read_identifier(src: Buffer) -> str:
    start = src.index
    while src.has_more() and src.peek() in IDENT_CHARS:
        src.advance()
    return src.source[start:src.index]


def next_token(src: Buffer):
    """Read and return the next token from src, or None at end of input.

    Numerals are returned as Python numbers; every other token is a str.
    """
    while src.has_more() and src.peek() in WHITESPACE:
        src.advance()
    if not src.has_more():
        return None
    c = src.peek()
    if c in DELIMITERS:
        src.advance()
        return c
    if _starts_numeral(src):
        return _read_numeral(src)
    if c in IDENT_START:
        return _read_identifier(src)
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


class _Parser:
    """Recursive-descent parser over a token list."""

    def __init__(self, tokens: list) -> None:
        self.tokens = tokens
        self.pos = 0

    def _peek(self):
        if self.pos >= len(self.tokens):
            return None
        return self.tokens[self.pos]

    def parse_expression(self) -> Expr:
        expr = self.parse_primary()
        # Postfix call expressions: primary '(' args ')'
        while self._peek() == "(":
            self.pos += 1
            operands = []
            if self._peek() == ")":
                self.pos += 1
            else:
                while True:
                    operands.append(self.parse_expression())
                    tok = self._peek()
                    if tok is None:
                        raise SyntaxError("Incomplete expression")
                    if tok == ",":
                        self.pos += 1
                        continue
                    if tok == ")":
                        self.pos += 1
                        break
                    raise SyntaxError(f"Unexpected token '{tok}' in call arguments")
            expr = CallExpr(expr, operands)
        return expr

    def parse_primary(self) -> Expr:
        tok = self._peek()
        if tok is None:
            raise SyntaxError("Incomplete expression")
        if isinstance(tok, (int, float)):
            self.pos += 1
            return Literal(tok)
        if tok == "lambda":
            return self.parse_lambda()
        if tok == "(":
            self.pos += 1
            expr = self.parse_expression()
            closing = self._peek()
            if closing is None:
                raise SyntaxError("Incomplete expression")
            if closing != ")":
                raise SyntaxError(f"Expected ')' but found '{closing}'")
            self.pos += 1
            return expr
        if isinstance(tok, str) and _IDENT_RE.match(tok):
            self.pos += 1
            return Name(tok)
        raise SyntaxError(f"Unexpected token '{tok}'")

    def parse_lambda(self) -> Expr:
        self.pos += 1  # consume 'lambda'
        params = []
        if self._peek() == ":":
            self.pos += 1
        else:
            while True:
                tok = self._peek()
                if tok is None:
                    raise SyntaxError("Incomplete expression")
                if not (isinstance(tok, str) and tok != "lambda" and _IDENT_RE.match(tok)):
                    raise SyntaxError(f"'{tok}' is not a valid parameter name")
                params.append(tok)
                self.pos += 1
                sep = self._peek()
                if sep is None:
                    raise SyntaxError("Incomplete expression")
                if sep == ",":
                    self.pos += 1
                    continue
                if sep == ":":
                    self.pos += 1
                    break
                raise SyntaxError(f"Unexpected token '{sep}' in parameter list")
        body = self.parse_expression()
        return LambdaExpr(params, body)


def read(s: str) -> Expr:
    """Tokenize the string and parse exactly one expression from it."""
    tokens = tokenize(s)
    if not tokens:
        raise SyntaxError("Incomplete expression")
    parser = _Parser(tokens)
    expr = parser.parse_expression()
    if parser.pos < len(tokens):
        raise SyntaxError(f"Unexpected token '{tokens[parser.pos]}' after expression")
    return expr
