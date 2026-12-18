"""Lexical analysis (tokenize) and syntax analysis (read) for PyCombinator."""

import re

from .buffer import Buffer
from .expr import Literal, Name, CallExpr, LambdaExpr

DELIMITERS = ('(', ')', ',', ':')
KEYWORDS = ('lambda',)

_INT_RE = re.compile(r'-?[0-9]+')
_FLOAT_RE = re.compile(r'-?[0-9]+\.[0-9]+')


def _is_digit(c):
    return c is not None and '0' <= c <= '9'


def _is_name_start(c):
    return c is not None and (('a' <= c <= 'z') or ('A' <= c <= 'Z') or c == '_')


def _is_name_char(c):
    return _is_name_start(c) or _is_digit(c)


def next_token(src):
    """Read the next token from a character Buffer.

    Returns an int/float for numerals, a str for every other token,
    or None when the input is exhausted.
    Raises SyntaxError for characters that cannot start a token or
    for malformed numerals.
    """
    while src.has_next() and src.current().isspace():
        src.pop()
    c = src.current()
    if c is None:
        return None

    if c in DELIMITERS:
        src.pop()
        return c

    if _is_digit(c) or (c == '-' and _is_digit(src.peek())):
        chars = [src.pop()]
        while src.has_next() and (_is_name_char(src.current()) or src.current() == '.'):
            chars.append(src.pop())
        text = ''.join(chars)
        if _INT_RE.fullmatch(text):
            return int(text)
        if _FLOAT_RE.fullmatch(text):
            return float(text)
        raise SyntaxError(f"'{text}' is not a numeral")

    if _is_name_start(c):
        chars = []
        while src.has_next() and _is_name_char(src.current()):
            chars.append(src.pop())
        return ''.join(chars)

    raise SyntaxError(f"'{c}' is not a token")


def tokenize(s):
    """Convert a string into a list of tokens."""
    src = Buffer(s)
    tokens = []
    while True:
        tok = next_token(src)
        if tok is None:
            break
        tokens.append(tok)
    return tokens


def _is_number(tok):
    return isinstance(tok, (int, float)) and not isinstance(tok, bool)


def _is_name(tok):
    return (isinstance(tok, str) and tok not in DELIMITERS and tok not in KEYWORDS
            and len(tok) > 0 and _is_name_start(tok[0]))


def _expect(src, ch):
    if not src.has_next():
        raise SyntaxError("Incomplete expression")
    tok = src.pop()
    if tok != ch:
        raise SyntaxError(f"Expected '{ch}' but got '{tok}'")


def _read_operands(src):
    """Read call operands after an opening parenthesis has been consumed."""
    operands = []
    if src.current() == ')':
        src.pop()
        return operands
    while True:
        operands.append(_read_expr(src))
        if not src.has_next():
            raise SyntaxError("Incomplete expression")
        tok = src.pop()
        if tok == ',':
            continue
        if tok == ')':
            return operands
        raise SyntaxError(f"Expected ',' or ')' but got '{tok}'")


def _read_lambda(src):
    """Read a lambda expression after the 'lambda' keyword has been consumed."""
    params = []
    if src.current() != ':':
        while True:
            if not src.has_next():
                raise SyntaxError("Incomplete expression")
            tok = src.pop()
            if not _is_name(tok):
                raise SyntaxError(f"'{tok}' is not a valid parameter name")
            params.append(tok)
            if src.current() == ',':
                src.pop()
                continue
            break
    _expect(src, ':')
    body = _read_expr(src)
    return LambdaExpr(params, body)


def _read_expr(src):
    if not src.has_next():
        raise SyntaxError("Incomplete expression")
    tok = src.pop()

    if _is_number(tok):
        head = Literal(tok)
    elif tok == '(':
        head = _read_expr(src)
        _expect(src, ')')
    elif tok == 'lambda':
        return _read_lambda(src)
    elif _is_name(tok):
        head = Name(tok)
    else:
        raise SyntaxError(f"Unexpected token '{tok}'")

    while src.has_next() and src.current() == '(':
        src.pop()
        operands = _read_operands(src)
        head = CallExpr(head, operands)
    return head


def read(s):
    """Tokenize the string and parse exactly one expression from it."""
    tokens = Buffer(tokenize(s))
    expr = _read_expr(tokens)
    if tokens.has_next():
        raise SyntaxError(f"Unexpected token '{tokens.current()}' after expression")
    return expr
