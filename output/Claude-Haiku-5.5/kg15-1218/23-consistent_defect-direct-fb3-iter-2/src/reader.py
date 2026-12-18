"""Lexical analysis and syntax analysis for PyCombinator."""

import re

from src.buffer import Buffer
from src.expr import Literal, Name, CallExpr, LambdaExpr

DELIMITERS = ('(', ')', ',', ':')
KEYWORDS = ('lambda',)
NUMERAL_RE = re.compile(r'-?(?:[0-9]+\.[0-9]+|[0-9]+|\.[0-9]+)')


def _is_digit(ch):
    return '0' <= ch <= '9'


def _is_name_start(ch):
    return ch.isalpha() or ch == '_'


def _is_name_char(ch):
    return ch.isalnum() or ch == '_'


def tokenize(s):
    """Convert a string into a list of tokens.

    Numeral tokens are returned as Python int or float; every other token
    is returned as a str.
    """
    tokens = []
    i = 0
    n = len(s)
    while i < n:
        c = s[i]
        if c.isspace():
            i += 1
            continue
        if c in DELIMITERS:
            tokens.append(c)
            i += 1
            continue
        starts_numeral = _is_digit(c) or (
            c in '-.' and i + 1 < n and (_is_digit(s[i + 1]) or s[i + 1] == '.')
        )
        if starts_numeral:
            j = i + 1
            while j < n and (s[j].isalnum() or s[j] in '._'):
                j += 1
            text = s[i:j]
            if not NUMERAL_RE.fullmatch(text):
                raise SyntaxError(f"'{text}' is not a numeral")
            tokens.append(float(text) if '.' in text else int(text))
            i = j
            continue
        if _is_name_start(c):
            j = i + 1
            while j < n and _is_name_char(s[j]):
                j += 1
            tokens.append(s[i:j])
            i = j
            continue
        raise SyntaxError(f"'{c}' is not a token")
    return tokens


def next_token(src):
    """Consume and return the next token of the buffer.

    Raises SyntaxError("Incomplete expression") if no token remains.
    """
    token = src.current()
    if token is None:
        raise SyntaxError("Incomplete expression")
    src.pop()
    return token


def _require(src):
    token = src.current()
    if token is None:
        raise SyntaxError("Incomplete expression")
    return token


def _is_number(token):
    return isinstance(token, (int, float))


def _is_name(token):
    return (isinstance(token, str)
            and token not in DELIMITERS
            and token not in KEYWORDS)


def _expect(src, expected):
    token = _require(src)
    if token != expected:
        raise SyntaxError(f"Expected '{expected}' but found '{token}'")
    src.pop()


def _parse_operands(src):
    """Parse call operands after '(' has been consumed, through ')'."""
    operands = []
    if _require(src) == ')':
        src.pop()
        return operands
    while True:
        operands.append(_parse_expr(src))
        token = _require(src)
        if token == ',':
            src.pop()
            continue
        if token == ')':
            src.pop()
            return operands
        raise SyntaxError(f"Expected ',' or ')' but found '{token}'")


def _parse_lambda(src):
    src.pop()  # 'lambda'
    parameters = []
    if _require(src) != ':':
        while True:
            token = _require(src)
            if not _is_name(token):
                raise SyntaxError(f"'{token}' is not a valid parameter name")
            src.pop()
            parameters.append(token)
            following = _require(src)
            if following == ',':
                src.pop()
                continue
            if following == ':':
                break
            raise SyntaxError(f"Expected ',' or ':' but found '{following}'")
    _expect(src, ':')
    body = _parse_expr(src)
    return LambdaExpr(parameters, body)


def _parse_primary(src):
    token = _require(src)
    if token == 'lambda':
        return _parse_lambda(src)
    if _is_number(token):
        src.pop()
        return Literal(token)
    if token == '(':
        src.pop()
        expr = _parse_expr(src)
        _expect(src, ')')
        return expr
    if _is_name(token):
        src.pop()
        return Name(token)
    raise SyntaxError(f"Unexpected token '{token}'")


def _parse_expr(src):
    expr = _parse_primary(src)
    while src.current() == '(':
        src.pop()
        operands = _parse_operands(src)
        expr = CallExpr(expr, operands)
    return expr


def read(s):
    """Tokenize the string and parse exactly one expression from it."""
    src = Buffer(tokenize(s))
    if src.current() is None:
        raise SyntaxError("Incomplete expression")
    expr = _parse_expr(src)
    if src.current() is not None:
        raise SyntaxError(f"Unexpected token '{src.current()}' after expression")
    return expr
