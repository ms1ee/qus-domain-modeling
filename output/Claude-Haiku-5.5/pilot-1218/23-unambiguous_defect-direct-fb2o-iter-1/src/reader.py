"""Lexical analysis (tokenize) and syntax analysis (parse) for PyCombinator."""

import re

from src.buffer import Buffer
from src.expr import Literal, Name, CallExpr, LambdaExpr

DELIMITERS = ('(', ')', ',', ':')
KEYWORDS = ('lambda',)
OPERATORS = ('//', '**', '+', '-', '*', '/', '%')
OPERATOR_NAMES = {
    '+': 'add',
    '-': 'sub',
    '*': 'mul',
    '/': 'div',
    '%': 'mod',
    '//': 'floordiv',
    '**': 'pow',
}

_DIGITS = '0123456789'

# Numeral forms, tried in order. Prefixed integers come first; the decimal
# form (with optional fraction and exponent, and '_' digit separators) is last.
_NUMERAL_PATTERNS = [
    re.compile(r'0[xX][0-9a-fA-F](?:_?[0-9a-fA-F])*'),
    re.compile(r'0[oO][0-7](?:_?[0-7])*'),
    re.compile(r'0[bB][01](?:_?[01])*'),
    re.compile(
        r'(?:[0-9](?:_?[0-9])*(?:\.(?:[0-9](?:_?[0-9])*)?)?'
        r'|\.[0-9](?:_?[0-9])*)'
        r'(?:[eE][+-]?[0-9](?:_?[0-9])*)?'
    ),
]


def _is_identifier_text(token):
    return (
        isinstance(token, str)
        and token not in KEYWORDS
        and token not in DELIMITERS
        and token not in OPERATORS
        and (token[0].isalpha() or token[0] == '_')
    )


def _ends_operand(tokens):
    """Return True if the last token could end an operand (so a following sign is binary)."""
    if not tokens:
        return False
    last = tokens[-1]
    if isinstance(last, (int, float)):
        return True
    if last == ')':
        return True
    return _is_identifier_text(last)


def _starts_numeral(s, i):
    n = len(s)
    if i >= n:
        return False
    if s[i] in _DIGITS:
        return True
    return s[i] == '.' and i + 1 < n and s[i + 1] in _DIGITS


def _scan_numeral(s, start, begin):
    """Scan a numeral starting at index start. begin is where the (possibly signed) text starts."""
    n = len(s)
    match = None
    for pattern in _NUMERAL_PATTERNS:
        match = pattern.match(s, start)
        if match:
            break
    end = match.end()
    j = end
    while j < n and (s[j].isalnum() or s[j] in '._'):
        j += 1
    if j != end:
        raise SyntaxError(f"'{s[begin:j]}' is not a numeral")
    text = s[start:end].replace('_', '')
    if text[:2].lower() in ('0x', '0o', '0b'):
        value = int(text, 0)
    elif any(ch in text for ch in '.eE'):
        value = float(text)
    else:
        value = int(text)
    return value, j


def tokenize(s):
    """Split the string s into tokens.

    Numeral tokens are returned as Python int or float values; every other
    token (identifiers, the keyword 'lambda', delimiters, operators) is str.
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
        elif c in '+-' and _starts_numeral(s, i + 1) and not _ends_operand(tokens):
            value, i = _scan_numeral(s, i + 1, i)
            tokens.append(-value if c == '-' else value)
        elif _starts_numeral(s, i):
            value, i = _scan_numeral(s, i, i)
            tokens.append(value)
        elif s.startswith('//', i) or s.startswith('**', i):
            tokens.append(s[i:i + 2])
            i += 2
        elif c in '+-*/%':
            tokens.append(c)
            i += 1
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


def _is_operator(token, operators):
    return isinstance(token, str) and token in operators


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
            if not _is_identifier_text(name):
                raise SyntaxError(f"'{name}' is not a valid parameter name")
            params.append(name)
            if src.current() == ',':
                src.pop()
                continue
            break
    _expect(src, ':')
    body = parse_expression(src)
    return LambdaExpr(params, body)


def _parse_primary(src):
    token = next_token(src)
    if _is_keyword(token, 'lambda'):
        return _parse_lambda(src)
    if _is_keyword(token, '('):
        expr = parse_expression(src)
        _expect(src, ')')
        return expr
    if isinstance(token, (int, float)):
        return Literal(token)
    if _is_identifier_text(token):
        return Name(token)
    if _is_operator(token, OPERATOR_NAMES):
        return Name(OPERATOR_NAMES[token])
    raise SyntaxError(f"'{token}' is not expected here")


def _parse_postfix(src):
    expr = _parse_primary(src)
    while src.current() == '(':
        src.pop()
        operands = _parse_arguments(src)
        expr = CallExpr(expr, operands)
    return expr


def _parse_power(src):
    base = _parse_postfix(src)
    if _is_operator(src.current(), ('**',)):
        src.pop()
        exponent = _parse_unary(src)
        return CallExpr(Name('pow'), [base, exponent])
    return base


def _parse_unary(src):
    if _is_operator(src.current(), ('-',)):
        src.pop()
        return CallExpr(Name('neg'), [_parse_unary(src)])
    if _is_operator(src.current(), ('+',)):
        src.pop()
        return _parse_unary(src)
    return _parse_power(src)


def _parse_multiplicative(src):
    expr = _parse_unary(src)
    while _is_operator(src.current(), ('*', '/', '%', '//')):
        op = src.pop()
        right = _parse_unary(src)
        expr = CallExpr(Name(OPERATOR_NAMES[op]), [expr, right])
    return expr


def _parse_additive(src):
    expr = _parse_multiplicative(src)
    while _is_operator(src.current(), ('+', '-')):
        op = src.pop()
        right = _parse_multiplicative(src)
        expr = CallExpr(Name(OPERATOR_NAMES[op]), [expr, right])
    return expr


def parse_expression(src):
    """Parse one expression from the buffer src and return its AST."""
    return _parse_additive(src)


def read(s):
    """Tokenize the string s and parse exactly one expression from it."""
    src = Buffer(tokenize(s))
    expr = parse_expression(src)
    if src.has_more():
        raise SyntaxError(f"'{src.current()}' is not expected after the expression")
    return expr
