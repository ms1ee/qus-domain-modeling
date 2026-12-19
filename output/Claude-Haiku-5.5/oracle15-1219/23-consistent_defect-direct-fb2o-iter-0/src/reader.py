"""Lexical analysis and syntax analysis for PyCombinator."""

import re

from src.buffer import Buffer
from src.expr import Literal, Name, CallExpr, LambdaExpr

KEYWORDS = {'lambda'}
DELIMITERS = {'(', ')', ',', ':'}

NUMERAL_START = re.compile(r'-?\.?[0-9]')
NUMERAL_FULL = re.compile(r'-?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)')
IDENTIFIER_FULL = re.compile(r'[A-Za-z_][A-Za-z0-9_]*')

WHITESPACE = ' \t\r\n\f\v'


def _is_ascii_alnum(c):
    return c.isascii() and c.isalnum()


def _is_ident_start(c):
    return c.isascii() and (c.isalpha() or c == '_')


def _is_ident_char(c):
    return c.isascii() and (c.isalnum() or c == '_')


def _parse_numeral(text):
    if not NUMERAL_FULL.fullmatch(text):
        raise SyntaxError("'%s' is not a numeral" % text)
    if '.' in text:
        return float(text)
    return int(text)


def tokenize(s):
    """Convert a string into a list of tokens.

    Numeral tokens are Python numbers; every other token is a str.
    """
    tokens = []
    i = 0
    n = len(s)
    while i < n:
        c = s[i]
        if c in WHITESPACE:
            i += 1
            continue
        if c in DELIMITERS:
            tokens.append(c)
            i += 1
            continue
        if NUMERAL_START.match(s, i):
            j = i + 1
            while j < n and (_is_ascii_alnum(s[j]) or s[j] == '.'):
                j += 1
            tokens.append(_parse_numeral(s[i:j]))
            i = j
            continue
        if _is_ident_start(c):
            j = i + 1
            while j < n and _is_ident_char(s[j]):
                j += 1
            tokens.append(s[i:j])
            i = j
            continue
        raise SyntaxError("'%s' is not a token" % c)
    return tokens


def next_token(src: Buffer):
    """Consume and return the next token from the buffer."""
    if not src.has_more():
        raise SyntaxError("Incomplete expression")
    return src.pop()


def _is_number(token):
    return isinstance(token, (int, float)) and not isinstance(token, bool)


def _is_identifier(token):
    return (isinstance(token, str) and token not in KEYWORDS
            and IDENTIFIER_FULL.fullmatch(token) is not None)


def _expect(src, expected):
    token = next_token(src)
    if token != expected:
        raise SyntaxError("Unexpected token '%s'" % (token,))


def _parse_arguments(src):
    """Parse call arguments after the opening parenthesis has been consumed."""
    operands = []
    if src.current() == ')':
        src.pop()
        return operands
    while True:
        operands.append(_parse_expr(src))
        token = next_token(src)
        if token == ')':
            return operands
        if token == ',':
            continue
        raise SyntaxError("Unexpected token '%s'" % (token,))


def _parse_lambda(src):
    """Parse a lambda expression after the 'lambda' keyword has been consumed."""
    parameters = []
    token = next_token(src)
    if token != ':':
        while True:
            if not _is_identifier(token):
                raise SyntaxError("Unexpected token '%s'" % (token,))
            if token in parameters:
                raise SyntaxError("Duplicate parameter '%s'" % token)
            parameters.append(token)
            token = next_token(src)
            if token == ':':
                break
            if token == ',':
                token = next_token(src)
                continue
            raise SyntaxError("Unexpected token '%s'" % (token,))
    body = _parse_expr(src)
    return LambdaExpr(parameters, body)


def _parse_primary(src):
    token = next_token(src)
    if _is_number(token):
        return Literal(token)
    if token == 'lambda':
        return _parse_lambda(src)
    if token == '(':
        expr = _parse_expr(src)
        _expect(src, ')')
        return expr
    if _is_identifier(token):
        return Name(token)
    raise SyntaxError("Unexpected token '%s'" % (token,))


def _parse_expr(src):
    expr = _parse_primary(src)
    while src.current() == '(':
        src.pop()
        operands = _parse_arguments(src)
        expr = CallExpr(expr, operands)
    return expr


def read(s: str):
    """Tokenize the string and parse exactly one expression from it."""
    src = Buffer(tokenize(s))
    expr = _parse_expr(src)
    if src.has_more():
        raise SyntaxError("Unexpected token '%s'" % (src.current(),))
    return expr
