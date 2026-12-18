"""Lexical analysis and syntax analysis."""

import re

from .buffer import Buffer
from .expr import Literal, Name, CallExpr, LambdaExpr


_NUMERAL_RE = re.compile(r'-?(\d+(\.\d*)?|\.\d+)')
_IDENTIFIER_RE = re.compile(r'[A-Za-z_][A-Za-z0-9_]*')
_KEYWORD_LAMBDA = 'lambda'
_DELIMITERS = '(),:'


def _is_digit(c):
    return '0' <= c <= '9'


def _is_name_start(c):
    return c == '_' or ('a' <= c <= 'z') or ('A' <= c <= 'Z')


def _is_name_char(c):
    return _is_name_start(c) or _is_digit(c)


def tokenize(s):
    """Convert a string into a list of tokens.

    Numerals become Python numbers; every other token becomes a str.
    """
    tokens = []
    i = 0
    n = len(s)
    while i < n:
        c = s[i]
        if c.isspace():
            i += 1
            continue
        if c in _DELIMITERS:
            tokens.append(c)
            i += 1
            continue
        if _is_name_start(c):
            j = i + 1
            while j < n and _is_name_char(s[j]):
                j += 1
            tokens.append(s[i:j])
            i = j
            continue
        starts_numeral = (
            _is_digit(c)
            or (c == '.' and i + 1 < n and _is_digit(s[i + 1]))
            or (c == '-' and i + 1 < n and (_is_digit(s[i + 1]) or s[i + 1] == '.'))
        )
        if starts_numeral:
            j = i + 1
            while j < n and (_is_name_char(s[j]) or s[j] in '.-'):
                j += 1
            text = s[i:j]
            if not _NUMERAL_RE.fullmatch(text):
                raise SyntaxError(f"'{text}' is not a numeral")
            if '.' in text:
                tokens.append(float(text))
            else:
                tokens.append(int(text))
            i = j
            continue
        raise SyntaxError(f"'{c}' is not a token")
    return tokens


def _is_identifier(token):
    return (
        isinstance(token, str)
        and token != _KEYWORD_LAMBDA
        and _IDENTIFIER_RE.fullmatch(token) is not None
    )


def _is_number(token):
    return isinstance(token, (int, float)) and not isinstance(token, bool)


def _unexpected(token):
    return SyntaxError(f"Unexpected token '{token}'")


def _parse_primary(src):
    token = src.pop()

    if _is_number(token):
        return Literal(token)

    if token == '(':
        expr = next_token(src)
        closing = src.current()
        if closing is None:
            raise SyntaxError("Incomplete expression")
        if closing != ')':
            raise _unexpected(closing)
        src.pop()
        return expr

    if token == _KEYWORD_LAMBDA:
        parameters = []
        current = src.current()
        if current is None:
            raise SyntaxError("Incomplete expression")
        if current != ':':
            while True:
                name = src.pop()
                if not _is_identifier(name):
                    raise _unexpected(name)
                parameters.append(name)
                current = src.current()
                if current == ',':
                    src.pop()
                    continue
                break
        current = src.current()
        if current is None:
            raise SyntaxError("Incomplete expression")
        if current != ':':
            raise _unexpected(current)
        src.pop()
        body = next_token(src)
        return LambdaExpr(parameters, body)

    if _is_identifier(token):
        return Name(token)

    raise _unexpected(token)


def _parse_operands(src):
    """Parse call arguments; the opening '(' has already been consumed."""
    operands = []
    if src.current() == ')':
        src.pop()
        return operands
    while True:
        operands.append(next_token(src))
        current = src.current()
        if current is None:
            raise SyntaxError("Incomplete expression")
        if current == ',':
            src.pop()
            continue
        if current == ')':
            src.pop()
            return operands
        raise _unexpected(current)


def next_token(src: Buffer):
    """Parse one expression from the buffer, consuming its tokens."""
    expr = _parse_primary(src)
    while src.current() == '(':
        src.pop()
        operands = _parse_operands(src)
        expr = CallExpr(expr, operands)
    return expr


def read(s: str):
    """Tokenize the string and parse exactly one expression."""
    buf = Buffer(tokenize(s))
    if not buf.has_more():
        raise SyntaxError("Incomplete expression")
    expr = next_token(buf)
    if buf.has_more():
        raise _unexpected(buf.current())
    return expr
