"""Lexical analysis (tokenize) and syntax analysis (parse) for PyCombinator."""

import re

from src.buffer import Buffer
from src.expr import Literal, Name, CallExpr, LambdaExpr

DELIMITERS = ('(', ')', ',', ':')
KEYWORDS = ('lambda', 'fn')

_NUMERAL_RE = re.compile(r'-?[0-9]+(\.[0-9]+)?')


def _is_ident_start(c):
    return c == '_' or ('a' <= c <= 'z') or ('A' <= c <= 'Z')


def _is_ident_char(c):
    return _is_ident_start(c) or ('0' <= c <= '9')


def _is_numeral_char(c):
    return _is_ident_char(c) or c == '.'


def tokenize(s):
    """Convert a string into a list of tokens.

    Numeral tokens are returned as Python ints or floats; every other token
    (delimiters, keywords, identifiers) is returned as a str.

    Raises SyntaxError("'X' is not a token") for unknown characters and
    SyntaxError("'X' is not a numeral") for malformed numerals.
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
        elif ('0' <= c <= '9') or (c == '-' and i + 1 < n and '0' <= s[i + 1] <= '9'):
            j = i + 1
            while j < n and _is_numeral_char(s[j]):
                j += 1
            text = s[i:j]
            if not _NUMERAL_RE.fullmatch(text):
                raise SyntaxError(f"'{text}' is not a numeral")
            tokens.append(float(text) if '.' in text else int(text))
            i = j
        elif _is_ident_start(c):
            j = i + 1
            while j < n and _is_ident_char(s[j]):
                j += 1
            tokens.append(s[i:j])
            i = j
        else:
            raise SyntaxError(f"'{c}' is not a token")
    return tokens


def next_token(src: Buffer):
    """Consume and return the next token of the buffer."""
    return src.pop()


def _is_numeral(tok):
    return isinstance(tok, (int, float))


def _is_identifier(tok):
    return isinstance(tok, str) and tok not in DELIMITERS and tok not in KEYWORDS


def read(s):
    """Tokenize the string and parse exactly one expression from it."""
    src = Buffer(tokenize(s))
    if not src.has_more():
        raise SyntaxError("Incomplete expression")
    expr = read_expr(src)
    if src.has_more():
        raise SyntaxError(f"Unexpected token '{src.current()}' after expression")
    return expr


def read_expr(src):
    """expr := primary ( '(' operands ')' )*"""
    expr = read_primary(src)
    while src.has_more() and src.current() == '(':
        next_token(src)
        expr = CallExpr(expr, read_operands(src))
    return expr


def read_primary(src):
    """primary := numeral | name | '(' expr ')' | lambda"""
    tok = next_token(src)
    if _is_numeral(tok):
        return Literal(tok)
    if tok == '(':
        expr = read_expr(src)
        closing = next_token(src)
        if closing != ')':
            raise SyntaxError(f"Expected ')' but got '{closing}'")
        return expr
    if isinstance(tok, str) and tok in KEYWORDS:
        return read_lambda(src)
    if _is_identifier(tok):
        return Name(tok)
    raise SyntaxError(f"Unexpected token '{tok}'")


def read_operands(src):
    """Parse call operands; the opening '(' has already been consumed."""
    operands = []
    if src.has_more() and src.current() == ')':
        next_token(src)
        return operands
    while True:
        operands.append(read_expr(src))
        tok = next_token(src)
        if tok == ')':
            break
        if tok != ',':
            raise SyntaxError(f"Expected ',' or ')' but got '{tok}'")
    return operands


def read_lambda(src):
    """lambda := ('lambda' | 'fn') [param (',' param)*] ':' expr

    The keyword has already been consumed.
    """
    tok = next_token(src)
    if tok == ':':
        return LambdaExpr([], read_expr(src))
    params = []
    while True:
        if not _is_identifier(tok):
            raise SyntaxError(f"'{tok}' is not a parameter name")
        if tok in params:
            raise SyntaxError(f"Duplicate parameter '{tok}'")
        params.append(tok)
        tok = next_token(src)
        if tok == ':':
            break
        if tok != ',':
            raise SyntaxError(f"Expected ',' or ':' but got '{tok}'")
        tok = next_token(src)
    return LambdaExpr(params, read_expr(src))
