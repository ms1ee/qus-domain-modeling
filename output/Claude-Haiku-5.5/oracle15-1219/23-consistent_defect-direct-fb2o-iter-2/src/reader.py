"""Lexical analysis (tokenize) and syntax analysis (parse) for PyCombinator."""

import re

from src.buffer import Buffer
from src.expr import Literal, Name, CallExpr, LambdaExpr

DELIMITERS = ('(', ')', ',', ':')
KEYWORDS = ('lambda',)
_NUMERAL_PATTERN = re.compile(r'-?[0-9]+(\.[0-9]+)?')


def _is_digit(c):
    return c is not None and '0' <= c <= '9'


def _is_identifier_start(c):
    return c is not None and ('a' <= c <= 'z' or 'A' <= c <= 'Z' or c == '_')


def _is_identifier_char(c):
    return _is_identifier_start(c) or _is_digit(c)


def _is_numeral_char(c):
    return _is_identifier_char(c) or c == '.'


def next_token(src):
    """Read the next token from the character buffer `src`.

    Whitespace is skipped. Returns None when the buffer is exhausted.
    Numerals are returned as Python numbers, every other token as str.
    """
    while src.current() is not None and src.current().isspace():
        src.pop()
    c = src.current()
    if c is None:
        return None

    if c in DELIMITERS:
        src.pop()
        return c

    if _is_digit(c) or (c == '-' and _is_digit(src.peek())):
        text = src.pop()
        while _is_numeral_char(src.current()):
            text += src.pop()
        if not _NUMERAL_PATTERN.fullmatch(text):
            raise SyntaxError(f"'{text}' is not a numeral")
        if '.' in text:
            return float(text)
        return int(text)

    if _is_identifier_start(c):
        name = src.pop()
        while _is_identifier_char(src.current()):
            name += src.pop()
        return name

    raise SyntaxError(f"'{c}' is not a token")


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


def _current_or_incomplete(tokens):
    tok = tokens.current()
    if tok is None:
        raise SyntaxError("Incomplete expression")
    return tok


def _expect(tokens, delimiter):
    tok = _current_or_incomplete(tokens)
    if tok != delimiter:
        raise SyntaxError(f"Expected '{delimiter}' but found '{tok}'")
    tokens.pop()


def _is_name(tok):
    return (isinstance(tok, str)
            and tok not in DELIMITERS
            and tok not in KEYWORDS)


def _parse_expression(tokens):
    """expression := primary ( '(' operands ')' )*"""
    expr = _parse_primary(tokens)
    while tokens.current() == '(':
        tokens.pop()
        operands = _parse_operands(tokens)
        expr = CallExpr(expr, operands)
    return expr


def _parse_operands(tokens):
    """Parse comma-separated operands up to and including the closing ')'."""
    operands = []
    if _current_or_incomplete(tokens) == ')':
        tokens.pop()
        return operands
    while True:
        operands.append(_parse_expression(tokens))
        tok = _current_or_incomplete(tokens)
        if tok == ',':
            tokens.pop()
            continue
        if tok == ')':
            tokens.pop()
            return operands
        raise SyntaxError(f"'{tok}' is not expected here")


def _parse_primary(tokens):
    """primary := numeral | name | '(' expression ')' | lambda-expression"""
    tok = _current_or_incomplete(tokens)
    if not isinstance(tok, str):
        tokens.pop()
        return Literal(tok)
    if tok == '(':
        tokens.pop()
        expr = _parse_expression(tokens)
        _expect(tokens, ')')
        return expr
    if tok == 'lambda':
        tokens.pop()
        return _parse_lambda(tokens)
    if tok in DELIMITERS:
        raise SyntaxError(f"'{tok}' cannot start an expression")
    tokens.pop()
    return Name(tok)


def _parse_lambda(tokens):
    """lambda-expression := 'lambda' [name (',' name)*] ':' expression"""
    params = []
    if _current_or_incomplete(tokens) != ':':
        while True:
            tok = _current_or_incomplete(tokens)
            if not _is_name(tok):
                raise SyntaxError(f"'{tok}' is not a valid parameter name")
            tokens.pop()
            params.append(tok)
            if tokens.current() == ',':
                tokens.pop()
                continue
            break
    _expect(tokens, ':')
    body = _parse_expression(tokens)
    return LambdaExpr(params, body)


def read(s):
    """Tokenize the string and parse exactly one expression from it."""
    tokens = Buffer(tokenize(s))
    expr = _parse_expression(tokens)
    leftover = tokens.current()
    if leftover is not None:
        raise SyntaxError(f"'{leftover}' is unexpected after the expression")
    return expr
