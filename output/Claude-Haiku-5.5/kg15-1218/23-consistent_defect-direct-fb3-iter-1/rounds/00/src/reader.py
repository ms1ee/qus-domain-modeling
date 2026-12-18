"""Lexical analyzer and syntax analyzer for PyCombinator."""

import re

from src.buffer import Buffer
from src.expr import Literal, Name, CallExpr, LambdaExpr

DELIMITERS = ('(', ')', ',', ':')
KEYWORDS = {'lambda': 'lambda', 'fn': 'lambda'}
DIGITS = '0123456789'
IDENT_START = 'abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ_'
IDENT_PART = IDENT_START + DIGITS
NUMERAL_CHARS = IDENT_PART + '.-'
NUMERAL_PATTERN = re.compile(r'-?(?:\d+\.?\d*|\.\d+)')


def tokenize(s):
    """Convert a string into a list of tokens.

    Numeral tokens are Python numbers; every other token is a str.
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
        elif c in DIGITS or c in '-.':
            j = i + 1
            while j < n and s[j] in NUMERAL_CHARS:
                j += 1
            text = s[i:j]
            if NUMERAL_PATTERN.fullmatch(text) is None:
                raise SyntaxError(f"'{text}' is not a numeral")
            tokens.append(float(text) if '.' in text else int(text))
            i = j
        elif c in IDENT_START:
            j = i + 1
            while j < n and s[j] in IDENT_PART:
                j += 1
            word = s[i:j]
            tokens.append(KEYWORDS.get(word, word))
            i = j
        else:
            raise SyntaxError(f"'{c}' is not a token")
    return tokens


def next_token(src):
    """Consume and return the next token of the buffer."""
    if not src.has_more():
        raise SyntaxError("Incomplete expression")
    return src.pop()


def _is_name(tok):
    return (isinstance(tok, str)
            and tok not in DELIMITERS
            and tok != 'lambda')


def _read_expr(src):
    tok = next_token(src)
    if isinstance(tok, (int, float)):
        expr = Literal(tok)
    elif tok == '(':
        expr = _read_expr(src)
        close = next_token(src)
        if close != ')':
            raise SyntaxError(f"Expected ')' but got '{close}'")
    elif tok == 'lambda':
        expr = _read_lambda(src)
    elif _is_name(tok):
        expr = Name(tok)
    else:
        raise SyntaxError(f"Unexpected token '{tok}'")

    while src.has_more() and src.current() == '(':
        src.pop()
        operands = _read_operands(src)
        expr = CallExpr(expr, operands)
    return expr


def _read_operands(src):
    operands = []
    if src.has_more() and src.current() == ')':
        src.pop()
        return operands
    while True:
        operands.append(_read_expr(src))
        tok = next_token(src)
        if tok == ')':
            return operands
        if tok != ',':
            raise SyntaxError(f"Expected ',' or ')' but got '{tok}'")


def _read_lambda(src):
    params = []
    tok = next_token(src)
    if tok == ':':
        return LambdaExpr(params, _read_expr(src))
    while True:
        if not _is_name(tok):
            raise SyntaxError(f"Expected parameter name but got '{tok}'")
        if tok in params:
            raise SyntaxError(f"Duplicate parameter '{tok}'")
        params.append(tok)
        tok = next_token(src)
        if tok == ':':
            break
        if tok != ',':
            raise SyntaxError(f"Expected ',' or ':' but got '{tok}'")
        tok = next_token(src)
    body = _read_expr(src)
    return LambdaExpr(params, body)


def read(s):
    """Tokenize the string and parse exactly one expression from it."""
    src = Buffer(tokenize(s))
    expr = _read_expr(src)
    if src.has_more():
        raise SyntaxError(
            f"Unexpected token '{src.current()}' after expression")
    return expr
