"""Lexical and syntactic analysis for PyCombinator."""

import re

from src.buffer import Buffer
from src.expr import Literal, Name, CallExpr, LambdaExpr

DELIMITERS = ('(', ')', ',', ':')
KEYWORDS = ('lambda',)

_INT_PATTERN = re.compile(r'[+-]?[0-9]+')
_FLOAT_PATTERN = re.compile(
    r'[+-]?(?:[0-9]+\.[0-9]*|\.[0-9]+|[0-9]+)(?:[eE][+-]?[0-9]+)?')


def _is_digit(c):
    return c is not None and '0' <= c <= '9'


def _take_while(src, predicate):
    chars = []
    while src.has_more() and predicate(src.current()):
        chars.append(src.pop())
    return ''.join(chars)


def _read_numeral(src):
    """Read the raw text of a numeral, including an optional sign and exponent sign."""
    chars = []
    if src.current() in ('+', '-'):
        chars.append(src.pop())
    while src.has_more():
        ch = src.current()
        if ch.isalnum() or ch in '._':
            chars.append(src.pop())
        elif (ch in ('+', '-') and len(chars) >= 2
              and chars[-1] in ('e', 'E')
              and (_is_digit(chars[-2]) or chars[-2] == '.')):
            chars.append(src.pop())
        else:
            break
    return ''.join(chars)


def next_token(src):
    """Read the next token from the Buffer.

    Returns a Python number for numerals, a str for every other token,
    or None when the input is exhausted.
    """
    while src.has_more() and src.current().isspace():
        src.pop()
    c = src.current()
    if c is None:
        return None
    if c in DELIMITERS:
        src.pop()
        return c
    signed_start = c in ('+', '-') and (
        _is_digit(src.peek())
        or (src.peek() == '.' and _is_digit(src.peek(2))))
    if signed_start or _is_digit(c) or (c == '.' and _is_digit(src.peek())):
        text = _read_numeral(src)
        if _INT_PATTERN.fullmatch(text):
            return int(text)
        if _FLOAT_PATTERN.fullmatch(text):
            return float(text)
        raise SyntaxError(f"'{text}' is not a numeral")
    if c.isalpha() or c == '_':
        return _take_while(src, lambda ch: ch.isalnum() or ch == '_')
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


def _is_name(token):
    return (isinstance(token, str)
            and token not in DELIMITERS
            and token not in KEYWORDS
            and token.isidentifier())


def _expect(tokens, index, expected):
    if index >= len(tokens):
        raise SyntaxError("Incomplete expression")
    if tokens[index] != expected:
        raise SyntaxError(f"Expected '{expected}' but got '{tokens[index]}'")
    return index + 1


def _parse_expression(tokens, index):
    if index >= len(tokens):
        raise SyntaxError("Incomplete expression")
    if tokens[index] == 'lambda':
        return _parse_lambda(tokens, index)
    expr, index = _parse_primary(tokens, index)
    while index < len(tokens) and tokens[index] == '(':
        operands, index = _parse_operands(tokens, index + 1)
        expr = CallExpr(expr, operands)
    return expr, index


def _parse_lambda(tokens, index):
    index += 1  # skip 'lambda'
    params = []
    if index < len(tokens) and tokens[index] != ':':
        while True:
            if index >= len(tokens):
                raise SyntaxError("Incomplete expression")
            tok = tokens[index]
            if not _is_name(tok):
                raise SyntaxError(f"'{tok}' is not a parameter name")
            params.append(tok)
            index += 1
            if index < len(tokens) and tokens[index] == ',':
                index += 1
                continue
            break
    index = _expect(tokens, index, ':')
    body, index = _parse_expression(tokens, index)
    return LambdaExpr(params, body), index


def _parse_primary(tokens, index):
    if index >= len(tokens):
        raise SyntaxError("Incomplete expression")
    tok = tokens[index]
    if isinstance(tok, (int, float)):
        return Literal(tok), index + 1
    if tok == '(':
        expr, index = _parse_expression(tokens, index + 1)
        index = _expect(tokens, index, ')')
        return expr, index
    if _is_name(tok):
        return Name(tok), index + 1
    raise SyntaxError(f"Unexpected token '{tok}'")


def _parse_operands(tokens, index):
    """Parse call operands; index points just after the opening '('."""
    operands = []
    if index < len(tokens) and tokens[index] == ')':
        return operands, index + 1
    while True:
        expr, index = _parse_expression(tokens, index)
        operands.append(expr)
        if index >= len(tokens):
            raise SyntaxError("Incomplete expression")
        if tokens[index] == ',':
            index += 1
            continue
        index = _expect(tokens, index, ')')
        return operands, index


def read(s):
    """Tokenize the string and parse exactly one expression from it."""
    tokens = tokenize(s)
    if not tokens:
        raise SyntaxError("Incomplete expression")
    expr, index = _parse_expression(tokens, 0)
    if index < len(tokens):
        raise SyntaxError(f"Unexpected token '{tokens[index]}'")
    return expr
