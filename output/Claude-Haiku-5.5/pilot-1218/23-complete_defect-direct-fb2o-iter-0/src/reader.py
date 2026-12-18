"""Lexical analyzer (tokenizer) and syntax analyzer (parser) for PyCombinator."""

import re

from src.buffer import Buffer
from src.expr import Literal, Name, CallExpr, LambdaExpr

DELIMITERS = ('(', ')', ',', ':')
KEYWORDS = ('lambda',)
_DIGITS = '0123456789'
_INT_RE = re.compile(r'[+-]?[0-9]+')
_FLOAT_RE = re.compile(
    r'[+-]?(?:[0-9]+\.[0-9]*|\.[0-9]+)(?:[eE][+-]?[0-9]+)?|[+-]?[0-9]+[eE][+-]?[0-9]+'
)
_MANTISSA_RE = re.compile(r'[0-9.]+')


def _scan_numeral(s, i):
    """Return the end index of a numeral-like run starting at index i (unsigned body)."""
    start = i
    n = len(s)
    while i < n:
        c = s[i]
        if c.isalnum() or c == '.':
            i += 1
        elif (c in '+-' and i > start and s[i - 1] in 'eE'
              and _MANTISSA_RE.fullmatch(s[start:i - 1])):
            i += 1
        else:
            break
    return i


def _parse_numeral(text):
    """Convert numeral text (optionally signed) into a Python int or float."""
    if _INT_RE.fullmatch(text):
        return int(text)
    if _FLOAT_RE.fullmatch(text):
        return float(text)
    raise SyntaxError(f"'{text}' is not a numeral")


def tokenize(s):
    """Split a string into tokens.

    Numeral tokens are returned as Python numbers; every other token is a str.
    """
    tokens = []
    i = 0
    n = len(s)
    while i < n:
        c = s[i]
        if c.isspace():
            i += 1
        elif c in DELIMITERS:
            tokens.append(c)
            i += 1
        elif c in '+-' and i + 1 < n and (
                s[i + 1] in _DIGITS or (s[i + 1] == '.' and i + 2 < n and s[i + 2] in _DIGITS)):
            end = _scan_numeral(s, i + 1)
            tokens.append(_parse_numeral(s[i:end]))
            i = end
        elif c in _DIGITS or (c == '.' and i + 1 < n and s[i + 1] in _DIGITS):
            end = _scan_numeral(s, i)
            tokens.append(_parse_numeral(s[i:end]))
            i = end
        elif c.isalpha() or c == '_':
            end = i + 1
            while end < n and (s[end].isalnum() or s[end] == '_'):
                end += 1
            tokens.append(s[i:end])
            i = end
        else:
            raise SyntaxError(f"'{c}' is not a token")
    return tokens


def next_token(src: Buffer):
    """Consume and return the next token from the buffer."""
    return src.pop()


def _is_number(token):
    return isinstance(token, (int, float)) and not isinstance(token, bool)


def _is_name(token):
    if not isinstance(token, str):
        return False
    if token in DELIMITERS or token in KEYWORDS:
        return False
    return bool(token) and (token[0].isalpha() or token[0] == '_')


def _expect(src, expected):
    token = next_token(src)
    if token != expected:
        raise SyntaxError(f"Unexpected token '{token}'")


def _read_operands(src):
    """Read call operands; the opening '(' has already been consumed."""
    operands = []
    if src.current() == ')':
        next_token(src)
        return operands
    while True:
        operands.append(_read_expr(src))
        token = next_token(src)
        if token == ')':
            return operands
        if token == ',':
            continue
        raise SyntaxError(f"Unexpected token '{token}'")


def _read_lambda(src):
    """Read a lambda expression; the 'lambda' keyword has already been consumed."""
    parameters = []
    if src.current() != ':':
        while True:
            name = next_token(src)
            if not _is_name(name):
                raise SyntaxError(f"Unexpected token '{name}'")
            parameters.append(name)
            if src.current() == ',':
                next_token(src)
                continue
            break
    _expect(src, ':')
    body = _read_expr(src)
    return LambdaExpr(parameters, body)


def _read_expr(src):
    """Parse one expression from the buffer."""
    token = next_token(src)
    if _is_number(token):
        base = Literal(token)
    elif token == 'lambda':
        base = _read_lambda(src)
    elif token == '(':
        base = _read_expr(src)
        _expect(src, ')')
    elif _is_name(token):
        base = Name(token)
    else:
        raise SyntaxError(f"Unexpected token '{token}'")

    while src.has_more() and src.current() == '(':
        next_token(src)
        operands = _read_operands(src)
        base = CallExpr(base, operands)
    return base


def read(s: str):
    """Tokenize the string and parse exactly one expression from it."""
    src = Buffer(tokenize(s))
    expr = _read_expr(src)
    if src.has_more():
        raise SyntaxError(f"Unexpected token '{src.current()}'")
    return expr
