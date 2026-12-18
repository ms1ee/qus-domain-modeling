"""Lexical analysis (tokenize) and syntax analysis (parse) for PyCombinator.

Grammar:
    expr      := atom postfix*
    atom      := numeral | name | '(' expr ')' | 'lambda' params ':' expr
    postfix   := '(' [expr (',' expr)*] ')'
    params    := [name (',' name)*]
"""

import re

from src.buffer import Buffer
from src.expr import Literal, Name, CallExpr, LambdaExpr

_DELIMITERS = ('(', ')', ',', ':')
_KEYWORDS = ('lambda',)
_DIGITS = '0123456789'

_INT_RE = re.compile(r'-?[0-9]+')
_FLOAT_RE = re.compile(r'-?(?:[0-9]+\.[0-9]*|\.[0-9]+)')


# ---------------------------------------------------------------------------
# Lexical analysis
# ---------------------------------------------------------------------------

def _is_identifier_start(ch):
    return ch.isalpha() or ch == '_'


def _is_identifier_part(ch):
    return ch.isalnum() or ch == '_'


def _is_numeral_part(ch):
    return ch.isalnum() or ch in '_.'


def _parse_numeral(text):
    if _INT_RE.fullmatch(text):
        return int(text)
    if _FLOAT_RE.fullmatch(text):
        return float(text)
    raise SyntaxError(f"'{text}' is not a numeral")


def next_token(src):
    """Read the next token from the character Buffer `src`.

    Whitespace is skipped. Returns None when the input is exhausted.
    Numerals are returned as Python numbers; every other token as a str.
    """
    while src.has_more() and src.current().isspace():
        src.pop()
    ch = src.current()
    if ch is None:
        return None

    if ch in _DELIMITERS:
        src.pop()
        return ch

    if _is_identifier_start(ch):
        text = src.pop()
        while src.current() is not None and _is_identifier_part(src.current()):
            text += src.pop()
        return text

    if ch in _DIGITS or ch in '-.':
        text = src.pop()
        while src.current() is not None and _is_numeral_part(src.current()):
            text += src.pop()
        return _parse_numeral(text)

    raise SyntaxError(f"'{ch}' is not a token")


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


# ---------------------------------------------------------------------------
# Syntax analysis
# ---------------------------------------------------------------------------

def _is_numeral(token):
    return isinstance(token, (int, float)) and not isinstance(token, bool)


def _is_name(token):
    return isinstance(token, str) and token not in _DELIMITERS and token not in _KEYWORDS


def _unexpected(token):
    return SyntaxError(f"Unexpected token '{token}'")


def _expect(buf, delimiter):
    token = buf.current()
    if token is None:
        raise SyntaxError("Incomplete expression")
    if token != delimiter:
        raise _unexpected(token)
    buf.pop()


def _parse_operands(buf):
    """Parse call operands; the opening '(' has already been consumed."""
    if buf.current() == ')':
        buf.pop()
        return []
    operands = []
    while True:
        operands.append(_parse_expr(buf))
        token = buf.current()
        if token is None:
            raise SyntaxError("Incomplete expression")
        if token == ',':
            buf.pop()
            continue
        if token == ')':
            buf.pop()
            return operands
        raise _unexpected(token)


def _parse_params(buf):
    """Parse lambda parameters up to (not including) the ':' delimiter."""
    params = []
    token = buf.current()
    if token is None:
        raise SyntaxError("Incomplete expression")
    if token == ':':
        return params
    while True:
        token = buf.current()
        if token is None:
            raise SyntaxError("Incomplete expression")
        if not _is_name(token):
            raise _unexpected(token)
        if token in params:
            raise SyntaxError(f"Duplicate parameter '{token}'")
        params.append(token)
        buf.pop()
        token = buf.current()
        if token is None:
            raise SyntaxError("Incomplete expression")
        if token == ',':
            buf.pop()
            continue
        return params


def _parse_lambda(buf):
    """Parse 'lambda params: body'; the 'lambda' keyword has been consumed."""
    params = _parse_params(buf)
    _expect(buf, ':')
    body = _parse_expr(buf)
    return LambdaExpr(params, body)


def _parse_expr(buf):
    token = buf.current()
    if token is None:
        raise SyntaxError("Incomplete expression")

    if _is_numeral(token):
        buf.pop()
        expr = Literal(token)
    elif token == '(':
        buf.pop()
        expr = _parse_expr(buf)
        _expect(buf, ')')
    elif token == 'lambda':
        buf.pop()
        expr = _parse_lambda(buf)
    elif _is_name(token):
        buf.pop()
        expr = Name(token)
    else:
        raise _unexpected(token)

    while buf.current() == '(':
        buf.pop()
        operands = _parse_operands(buf)
        expr = CallExpr(expr, operands)
    return expr


def read(s):
    """Tokenize the string and parse exactly one expression from it."""
    tokens = tokenize(s)
    buf = Buffer(tokens)
    expr = _parse_expr(buf)
    leftover = buf.current()
    if leftover is not None:
        raise _unexpected(leftover)
    return expr
