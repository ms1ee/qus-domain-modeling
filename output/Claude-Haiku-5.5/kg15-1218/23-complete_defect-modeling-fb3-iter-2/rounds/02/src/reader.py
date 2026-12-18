"""Lexical analysis (tokenize) and syntax analysis (parse) for PyCombinator."""

import re

from src.buffer import Buffer
from src.expr import Literal, Name, CallExpr, LambdaExpr

DELIMITERS = ('(', ')', ',', ':')
KEYWORDS = ('lambda',)

_IDENT_START = set('abcdefghijklmnopqrstuvwxyz'
                   'ABCDEFGHIJKLMNOPQRSTUVWXYZ_')
_IDENT_CHARS = _IDENT_START | set('0123456789')
_INT_RE = re.compile(r'[0-9]+')
_FLOAT_RE = re.compile(r'(?:[0-9]+\.[0-9]*|\.[0-9]+|[0-9]+)(?:[eE][+-]?[0-9]+)?')
# Characters that may belong to a numeral being scanned. A '+' or '-' is only
# part of a numeral when it directly follows an exponent marker and precedes a digit.
_NUM_SCAN = re.compile(r'(?:[0-9A-Za-z_.]|(?<=[eE])[+-](?=[0-9]))+')
# Tokens after which a leading sign starts a signed numeral.
_SIGN_CONTEXT = ('(', ',', ':', 'lambda')
_SIGNS = ('+', '-')


def _is_numeral_start(s, i, tokens):
    """Return True if position i starts a numeral (possibly signed)."""
    c = s[i]
    nxt = s[i + 1] if i + 1 < len(s) else ''
    if c.isascii() and c.isdigit():
        return True
    if c == '.':
        return True
    if c in _SIGNS and (
            (nxt.isascii() and nxt.isdigit()) or nxt == '.'):
        if not tokens or (isinstance(tokens[-1], str)
                          and tokens[-1] in _SIGN_CONTEXT):
            return True
    return False


def tokenize(s):
    """Split source text into tokens.

    Numeral tokens are returned as Python numbers (int or float); every
    other token is returned as a str.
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
        if c in _IDENT_START:
            j = i
            while j < n and s[j] in _IDENT_CHARS:
                j += 1
            tokens.append(s[i:j])
            i = j
            continue
        if _is_numeral_start(s, i, tokens):
            negative = False
            start = i
            if c in _SIGNS:
                negative = (c == '-')
                i += 1
            m = _NUM_SCAN.match(s, i)
            end = m.end() if m else i
            body = s[i:end]
            text = s[start:end]
            if _INT_RE.fullmatch(body):
                value = int(body)
            elif _FLOAT_RE.fullmatch(body):
                value = float(body)
            else:
                raise SyntaxError(f"'{text}' is not a numeral")
            tokens.append(-value if negative else value)
            i = end
            continue
        raise SyntaxError(f"'{c}' is not a token")
    return tokens


def next_token(src: Buffer):
    """Consume and return the next token from the buffer."""
    token = src.current()
    if token is None:
        raise SyntaxError("Incomplete expression")
    src.pop()
    return token


def _unexpected(token):
    return SyntaxError(f"Unexpected token '{token}'")


def _is_identifier(token):
    return (isinstance(token, str)
            and token not in DELIMITERS
            and token not in KEYWORDS)


def _expect(src, expected):
    token = next_token(src)
    if token != expected:
        raise _unexpected(token)


def _parse_args(src):
    """Parse call arguments after '(' has been consumed, up to ')'."""
    args = []
    if src.current() == ')':
        src.pop()
        return args
    while True:
        args.append(_parse_expr(src))
        token = next_token(src)
        if token == ')':
            return args
        if token != ',':
            raise _unexpected(token)


def _parse_lambda(src):
    """Parse a lambda after the 'lambda' keyword has been consumed."""
    parameters = []
    if src.current() == ':':
        src.pop()
    else:
        while True:
            token = next_token(src)
            if not _is_identifier(token):
                raise _unexpected(token)
            parameters.append(token)
            separator = next_token(src)
            if separator == ':':
                break
            if separator != ',':
                raise _unexpected(separator)
    body = _parse_expr(src)
    return LambdaExpr(parameters, body)


def _parse_atom(src):
    token = next_token(src)
    if isinstance(token, (int, float)):
        return Literal(token)
    if token == '(':
        expr = _parse_expr(src)
        _expect(src, ')')
        return expr
    if _is_identifier(token):
        return Name(token)
    raise _unexpected(token)


def _parse_expr(src):
    token = src.current()
    if token is None:
        raise SyntaxError("Incomplete expression")
    if token == 'lambda':
        src.pop()
        return _parse_lambda(src)
    expr = _parse_atom(src)
    while src.current() == '(':
        src.pop()
        operands = _parse_args(src)
        expr = CallExpr(expr, operands)
    return expr


def read(s: str):
    """Tokenize the string and parse exactly one expression from it."""
    src = Buffer(tokenize(s))
    if not src.has_more():
        raise SyntaxError("Incomplete expression")
    expr = _parse_expr(src)
    if src.has_more():
        raise _unexpected(src.current())
    return expr
