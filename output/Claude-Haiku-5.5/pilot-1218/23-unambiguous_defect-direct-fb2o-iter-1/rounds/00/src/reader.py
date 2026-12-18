"""Lexical analysis (tokenize) and syntax analysis (parse) for PyCombinator."""

import re

from src.buffer import Buffer
from src.expr import Literal, Name, CallExpr, LambdaExpr

DELIMITERS = ('(', ')', ',', ':')
KEYWORDS = ('lambda',)

_DIGITS = '0123456789'
_NUMERAL_RE = re.compile(r'(?:[0-9]+\.?[0-9]*|\.[0-9]+)(?:[eE][+-]?[0-9]+)?')


def tokenize(s):
    """Split the string s into tokens.

    Numeral tokens are returned as Python int or float values; every other
    token (identifiers, the keyword 'lambda', delimiters) is returned as str.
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
        elif c in _DIGITS or (c == '.' and i + 1 < n and s[i + 1] in _DIGITS):
            m = _NUMERAL_RE.match(s, i)
            end = m.end()
            j = end
            while j < n and (s[j].isalnum() or s[j] in '._'):
                j += 1
            text = s[i:j]
            if j != end:
                raise SyntaxError(f"'{text}' is not a numeral")
            if any(ch in text for ch in '.eE'):
                tokens.append(float(text))
            else:
                tokens.append(int(text))
            i = j
        elif c.isalpha() or c == '_':
            j = i
            while j < n and (s[j].isalnum() or s[j] == '_'):
                j += 1
            tokens.append(s[i:j])
            i = j
        else:
            raise SyntaxError(f"'{c}' is not a token")
    return tokens


def next_token(src):
    """Consume and return the next token from the buffer src.

    Raises SyntaxError("Incomplete expression") if no tokens remain.
    """
    if not src.has_more():
        raise SyntaxError("Incomplete expression")
    return src.pop()


def _is_keyword(token, keyword):
    return isinstance(token, str) and token == keyword


def _is_name(token):
    return isinstance(token, str) and token not in DELIMITERS and token not in KEYWORDS


def _expect(src, expected):
    token = next_token(src)
    if token != expected:
        raise SyntaxError(f"Expected '{expected}' but found '{token}'")


def _parse_arguments(src):
    """Parse call arguments; the opening '(' has already been consumed."""
    operands = []
    if src.current() == ')':
        src.pop()
        return operands
    while True:
        operands.append(parse_expression(src))
        token = next_token(src)
        if token == ',':
            continue
        if token == ')':
            return operands
        raise SyntaxError(f"Expected ',' or ')' but found '{token}'")


def _parse_lambda(src):
    """Parse 'lambda [params]: body'; the keyword has already been consumed."""
    params = []
    if src.current() != ':':
        while True:
            name = next_token(src)
            if not _is_name(name):
                raise SyntaxError(f"'{name}' is not a valid parameter name")
            params.append(name)
            if src.current() == ',':
                src.pop()
                continue
            break
    _expect(src, ':')
    body = parse_expression(src)
    return LambdaExpr(params, body)


def parse_expression(src):
    """Parse one expression from the buffer src and return its AST."""
    token = next_token(src)
    if _is_keyword(token, 'lambda'):
        expr = _parse_lambda(src)
    elif _is_keyword(token, '('):
        expr = parse_expression(src)
        _expect(src, ')')
    elif isinstance(token, (int, float)):
        expr = Literal(token)
    elif _is_name(token):
        expr = Name(token)
    else:
        raise SyntaxError(f"'{token}' is not expected here")

    # Postfix call expressions, e.g. f(1)(2) or (lambda x: x)(3).
    while src.current() == '(':
        src.pop()
        operands = _parse_arguments(src)
        expr = CallExpr(expr, operands)
    return expr


def read(s):
    """Tokenize the string s and parse exactly one expression from it."""
    src = Buffer(tokenize(s))
    expr = parse_expression(src)
    if src.has_more():
        raise SyntaxError(f"'{src.current()}' is not expected after the expression")
    return expr
