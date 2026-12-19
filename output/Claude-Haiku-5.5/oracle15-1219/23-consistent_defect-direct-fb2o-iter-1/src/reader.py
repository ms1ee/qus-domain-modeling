"""Lexical and syntactic analysis for PyCombinator."""

import re

from src.buffer import Buffer
from src.expr import Literal, Name, CallExpr, LambdaExpr

DELIMITERS = ('(', ')', ',', ':')
DIGITS = '0123456789'
KEYWORD_LAMBDA = 'lambda'

_NUMERAL_PATTERN = re.compile(r'-?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)')


def _at(char, chars):
    """Return True if `char` is not None and occurs in `chars`."""
    return char is not None and char in chars


def _is_ident_start(char):
    return char.isascii() and (char.isalpha() or char == '_')


def _is_ident_char(char):
    return _is_ident_start(char) or char in DIGITS


def _read_word(src, predicate):
    """Consume consecutive characters satisfying predicate and return them as a string."""
    chars = []
    while src.current() is not None and predicate(src.current()):
        chars.append(src.pop())
    return ''.join(chars)


def next_token(src):
    """Consume characters from `src` and return the next token.

    Numerals are returned as Python int/float, other tokens as str.
    Returns None when the buffer is exhausted.
    """
    while src.current() is not None and src.current().isspace():
        src.pop()
    char = src.current()
    if char is None:
        return None

    if char in DELIMITERS:
        src.pop()
        return char

    if (char in DIGITS or char == '.' or
            (char == '-' and _at(src.peek(), DIGITS + '.'))):
        text = src.pop()
        text += _read_word(src, lambda c: _is_ident_char(c) or c == '.')
        if not _NUMERAL_PATTERN.fullmatch(text):
            raise SyntaxError(f"'{text}' is not a numeral")
        try:
            if '.' in text:
                return float(text)
            return int(text)
        except ValueError:
            raise SyntaxError(f"'{text}' is not a numeral") from None

    if _is_ident_start(char):
        return _read_word(src, _is_ident_char)

    raise SyntaxError(f"'{char}' is not a token")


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


def _is_name(token):
    """Return True if the token is an identifier (not a delimiter or keyword)."""
    return (isinstance(token, str) and token not in DELIMITERS
            and token != KEYWORD_LAMBDA)


def _expect(src, expected):
    current = src.current()
    if current is None:
        raise SyntaxError("Incomplete expression")
    if current != expected:
        raise SyntaxError(f"Unexpected token '{current}', expected '{expected}'")
    src.pop()


def _read_operands(src):
    """Parse call operands; the opening '(' has already been consumed."""
    operands = []
    if src.current() == ')':
        src.pop()
        return operands
    while True:
        operands.append(_read_expr(src))
        current = src.current()
        if current is None:
            raise SyntaxError("Incomplete expression")
        if current == ',':
            src.pop()
            continue
        if current == ')':
            src.pop()
            return operands
        raise SyntaxError(f"Unexpected token '{current}'")


def _read_lambda(src):
    """Parse a lambda expression; the 'lambda' keyword has already been consumed."""
    parameters = []
    if src.current() != ':':
        while True:
            token = src.current()
            if token is None:
                raise SyntaxError("Incomplete expression")
            if not _is_name(token):
                raise SyntaxError(f"Unexpected token '{token}' in parameter list")
            parameters.append(token)
            src.pop()
            if src.current() == ',':
                src.pop()
                continue
            break
    _expect(src, ':')
    body = _read_expr(src)
    return LambdaExpr(parameters, body)


def _read_primary(src):
    token = src.current()
    if token is None:
        raise SyntaxError("Incomplete expression")
    if isinstance(token, (int, float)):
        src.pop()
        return Literal(token)
    if token == '(':
        src.pop()
        expr = _read_expr(src)
        _expect(src, ')')
        return expr
    if token == KEYWORD_LAMBDA:
        src.pop()
        return _read_lambda(src)
    if _is_name(token):
        src.pop()
        return Name(token)
    raise SyntaxError(f"Unexpected token '{token}'")


def _read_expr(src):
    """Parse an expression, including any postfix call suffixes."""
    expr = _read_primary(src)
    while src.current() == '(':
        src.pop()
        expr = CallExpr(expr, _read_operands(src))
    return expr


def read(s):
    """Tokenize the string and parse exactly one expression from it."""
    tokens = tokenize(s)
    src = Buffer(tokens)
    expr = _read_expr(src)
    if src.current() is not None:
        raise SyntaxError(
            f"Unexpected token '{src.current()}' after complete expression")
    return expr
