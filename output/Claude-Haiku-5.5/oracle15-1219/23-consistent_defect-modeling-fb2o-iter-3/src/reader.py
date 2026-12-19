"""Lexical and syntactic analysis for PyCombinator."""

import re

from src.buffer import Buffer
from src.expr import Literal, Name, CallExpr, LambdaExpr

DELIMITERS = {'(', ')', ',', ':'}
KEYWORDS = {'lambda': 'lambda', 'fn': 'lambda'}
_NUMERAL_RE = re.compile(r'-?[0-9]+(\.[0-9]+)?$')


def _is_digit(c):
    return '0' <= c <= '9'


def _is_ident_start(c):
    return c == '_' or ('a' <= c <= 'z') or ('A' <= c <= 'Z')


def _is_ident_char(c):
    return _is_ident_start(c) or _is_digit(c)


def _is_numeral_char(c):
    return _is_ident_char(c) or c == '.'


def tokenize(s):
    """Convert a string into a list of tokens.

    Numerals become Python numbers (int or float); every other token is a str.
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
        if _is_digit(c) or (c == '-' and i + 1 < n and _is_digit(s[i + 1])):
            start = i
            if c == '-':
                i += 1
            while i < n and _is_numeral_char(s[i]):
                i += 1
            text = s[start:i]
            if not _NUMERAL_RE.match(text):
                raise SyntaxError(f"'{text}' is not a numeral")
            if '.' in text:
                tokens.append(float(text))
            else:
                tokens.append(int(text))
            continue
        if _is_ident_start(c):
            start = i
            while i < n and _is_ident_char(s[i]):
                i += 1
            word = s[start:i]
            tokens.append(KEYWORDS.get(word, word))
            continue
        raise SyntaxError(f"'{c}' is not a token")
    return tokens


def next_token(src: Buffer):
    """Consume and return the next token of the buffer."""
    token = src.pop()
    if token is None:
        raise SyntaxError("Incomplete expression")
    return token


def _is_number(token):
    return isinstance(token, (int, float)) and not isinstance(token, bool)


def _is_name(token):
    return isinstance(token, str) and token not in DELIMITERS and token != 'lambda'


def _parse_expr(src):
    expr = _parse_primary(src)
    while src.current() == '(':
        src.pop()
        operands = _parse_operands(src)
        expr = CallExpr(expr, operands)
    return expr


def _parse_primary(src):
    token = next_token(src)
    if _is_number(token):
        return Literal(token)
    if token == 'lambda':
        return _parse_lambda(src)
    if token == '(':
        expr = _parse_expr(src)
        closing = next_token(src)
        if closing != ')':
            raise SyntaxError(f"Expected ')' but found '{closing}'")
        return expr
    if _is_name(token):
        return Name(token)
    raise SyntaxError(f"Unexpected token '{token}'")


def _parse_lambda(src):
    parameters = []
    if src.current() == ':':
        src.pop()
    else:
        while True:
            param = next_token(src)
            if not _is_name(param):
                raise SyntaxError(f"'{param}' is not a valid parameter name")
            if param in parameters:
                raise SyntaxError(f"Duplicate parameter name '{param}'")
            parameters.append(param)
            separator = next_token(src)
            if separator == ':':
                break
            if separator != ',':
                raise SyntaxError(f"Expected ',' or ':' but found '{separator}'")
    body = _parse_expr(src)
    return LambdaExpr(parameters, body)


def _parse_operands(src):
    operands = []
    if src.current() == ')':
        src.pop()
        return operands
    while True:
        operands.append(_parse_expr(src))
        separator = next_token(src)
        if separator == ')':
            return operands
        if separator != ',':
            raise SyntaxError(f"Expected ',' or ')' but found '{separator}'")


def read(s: str):
    """Tokenize the string and parse exactly one expression from it."""
    tokens = tokenize(s)
    if not tokens:
        raise SyntaxError("Incomplete expression")
    src = Buffer(tokens)
    expr = _parse_expr(src)
    if src.current() is not None:
        raise SyntaxError(f"Unexpected token '{src.current()}'")
    return expr
