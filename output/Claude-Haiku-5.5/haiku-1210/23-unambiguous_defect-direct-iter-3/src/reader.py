"""Lexical analysis and syntactic analysis for PyCombinator."""

import re
import string

from src.buffer import Buffer
from src.expr import CallExpr, LambdaExpr, Literal, Name

DELIMITERS = ('(', ')', ',', ':')
KEYWORDS = ('lambda',)

_INT_PATTERN = re.compile(r'[0-9]+')
_FLOAT_PATTERN = re.compile(r'(?:[0-9]+\.[0-9]*|\.[0-9]+|[0-9]+)(?:[eE][+-]?[0-9]+)?')
_IDENT_START = string.ascii_letters + '_'
_IDENT_PART = string.ascii_letters + string.digits + '_'
_NUMERAL_CHARS = string.ascii_letters + string.digits + '_.'
_DIGITS = string.digits


def _read_numeral(src):
    """Read a numeral starting at the current position of `src`."""
    chars = []
    while True:
        char = src.current()
        if char is None:
            break
        if char in _NUMERAL_CHARS:
            chars.append(src.pop())
            continue
        # Exponent sign such as the '+' in 1e+5.
        if (char in '+-' and chars and chars[-1] in 'eE'
                and (chars[0] in _DIGITS or chars[0] == '.')):
            chars.append(src.pop())
            continue
        break
    text = ''.join(chars)
    if _INT_PATTERN.fullmatch(text):
        return int(text)
    if _FLOAT_PATTERN.fullmatch(text):
        return float(text)
    raise SyntaxError(f"'{text}' is not a numeral")


def next_token(src):
    """Read the next token from the character buffer `src`.

    Whitespace is skipped. Returns a number for numeral tokens, a string for
    every other token, or None when the input is exhausted.
    """
    while src.current() is not None and src.current().isspace():
        src.pop()
    char = src.current()
    if char is None:
        return None
    if char in DELIMITERS:
        src.pop()
        return char
    if char in _DIGITS:
        return _read_numeral(src)
    if char == '.':
        following = src.peek()
        if following is not None and following in _DIGITS:
            return _read_numeral(src)
        raise SyntaxError(f"'{char}' is not a token")
    if char in _IDENT_START:
        chars = []
        while src.current() is not None and src.current() in _IDENT_PART:
            chars.append(src.pop())
        return ''.join(chars)
    raise SyntaxError(f"'{char}' is not a token")


def tokenize(s):
    """Convert the string `s` into a list of tokens."""
    src = Buffer(s)
    tokens = []
    while True:
        token = next_token(src)
        if token is None:
            break
        tokens.append(token)
    return tokens


def _is_number(token):
    return isinstance(token, (int, float)) and not isinstance(token, bool)


def _is_name(token):
    return (isinstance(token, str)
            and token not in DELIMITERS
            and token not in KEYWORDS
            and token.isidentifier())


def _unexpected(token):
    return SyntaxError(f"Unexpected token '{token}'")


class _Parser:
    """Recursive-descent parser over a list of tokens."""

    def __init__(self, tokens):
        self.tokens = tokens
        self.pos = 0

    def peek(self):
        if self.pos < len(self.tokens):
            return self.tokens[self.pos]
        return None

    def next(self):
        if self.pos >= len(self.tokens):
            raise SyntaxError("Incomplete expression")
        token = self.tokens[self.pos]
        self.pos += 1
        return token

    def parse_expression(self):
        token = self.peek()
        if token is None:
            raise SyntaxError("Incomplete expression")
        if token == 'lambda':
            expr = self.parse_lambda()
        else:
            expr = self.parse_primary()
        while self.peek() == '(':
            self.next()
            operands = self.parse_operands()
            expr = CallExpr(expr, operands)
        return expr

    def parse_primary(self):
        token = self.next()
        if _is_number(token):
            return Literal(token)
        if token == '(':
            expr = self.parse_expression()
            closing = self.next()
            if closing != ')':
                raise _unexpected(closing)
            return expr
        if _is_name(token):
            return Name(token)
        raise _unexpected(token)

    def parse_operands(self):
        operands = []
        if self.peek() == ')':
            self.next()
            return operands
        while True:
            operands.append(self.parse_expression())
            token = self.next()
            if token == ')':
                return operands
            if token == ',':
                continue
            raise _unexpected(token)

    def parse_lambda(self):
        self.next()  # consume 'lambda'
        parameters = []
        if self.peek() == ':':
            self.next()
        else:
            while True:
                token = self.next()
                if not _is_name(token):
                    raise _unexpected(token)
                parameters.append(token)
                token = self.next()
                if token == ':':
                    break
                if token == ',':
                    continue
                raise _unexpected(token)
        body = self.parse_expression()
        return LambdaExpr(parameters, body)


def read(s):
    """Tokenize the string `s` and parse exactly one expression from it."""
    tokens = tokenize(s)
    parser = _Parser(tokens)
    expr = parser.parse_expression()
    if parser.pos < len(tokens):
        raise _unexpected(tokens[parser.pos])
    return expr
