"""Lexical analysis (tokenize) and syntactic analysis (parse) for PyCombinator."""

import re

from src.buffer import Buffer
from src.expr import CallExpr, LambdaExpr, Literal, Name

_DELIMITERS = ('(', ')', ',', ':')
_KEYWORDS = ('lambda',)
_IDENT_RE = re.compile(r'[A-Za-z_][A-Za-z0-9_]*')
# Numerals: integers, decimals (also ".5"), and optional exponent part.
_NUMERAL_RE = re.compile(
    r'[0-9]+(?:\.[0-9]*)?(?:[eE][+-]?[0-9]+)?'
    r'|\.[0-9]+(?:[eE][+-]?[0-9]+)?'
)


def _is_digit(c):
    return '0' <= c <= '9'


def _is_ident_start(c):
    return c.isascii() and (c.isalpha() or c == '_')


def _is_ident_char(c):
    return c.isascii() and (c.isalnum() or c == '_')


def _is_numeral_char(c):
    return c.isascii() and (c.isalnum() or c in '._')


def _starts_numeral(s, i, n):
    c = s[i]
    if _is_digit(c):
        return True
    return c == '.' and i + 1 < n and _is_digit(s[i + 1])


def tokenize(s):
    """Split a string into tokens.

    Numeral tokens (including negative numbers such as -3 or -2.5) are returned
    as Python int/float; every other token is a str.
    """
    tokens = []
    i = 0
    n = len(s)
    while i < n:
        c = s[i]
        if c.isspace():
            i += 1
        elif c in _DELIMITERS:
            tokens.append(c)
            i += 1
        elif (c == '-' and i + 1 < n and _starts_numeral(s, i + 1, n)) or _starts_numeral(s, i, n):
            neg = c == '-'
            start = i + 1 if neg else i
            m = _NUMERAL_RE.match(s, start)
            j = m.end()
            if j < n and _is_numeral_char(s[j]):
                k = j
                while k < n and _is_numeral_char(s[k]):
                    k += 1
                raise SyntaxError(f"'{s[i:k]}' is not a numeral")
            text = m.group()
            if any(ch in text for ch in '.eE'):
                value = float(text)
            else:
                value = int(text)
            tokens.append(-value if neg else value)
            i = j
        elif _is_ident_start(c):
            j = i
            while j < n and _is_ident_char(s[j]):
                j += 1
            tokens.append(s[i:j])
            i = j
        else:
            raise SyntaxError(f"'{c}' is not a token")
    return tokens


def next_token(src: Buffer):
    """Consume and return the next token of the buffer."""
    if src.current() is None:
        raise SyntaxError("Incomplete expression")
    return src.pop()


def _is_numeric(tok):
    return isinstance(tok, (int, float)) and not isinstance(tok, bool)


def _is_name(tok):
    return isinstance(tok, str) and tok not in _KEYWORDS and _IDENT_RE.fullmatch(tok) is not None


def _parse_expr(src: Buffer):
    expr = _parse_primary(src)
    while src.current() == '(':
        next_token(src)  # consume '('
        operands = []
        if src.current() == ')':
            next_token(src)
        else:
            while True:
                operands.append(_parse_expr(src))
                tok = next_token(src)
                if tok == ')':
                    break
                if tok != ',':
                    raise SyntaxError(f"Expected ',' or ')' but got '{tok}'")
        expr = CallExpr(expr, operands)
    return expr


def _parse_primary(src: Buffer):
    tok = next_token(src)
    if _is_numeric(tok):
        return Literal(tok)
    if tok == '(':
        expr = _parse_expr(src)
        closing = next_token(src)
        if closing != ')':
            raise SyntaxError(f"Expected ')' but got '{closing}'")
        return expr
    if tok == 'lambda':
        return _parse_lambda(src)
    if _is_name(tok):
        return Name(tok)
    raise SyntaxError(f"Unexpected token '{tok}'")


def _parse_lambda(src: Buffer):
    parameters = []
    if src.current() == ':':
        next_token(src)
    else:
        while True:
            tok = next_token(src)
            if not _is_name(tok):
                raise SyntaxError(f"'{tok}' is not a valid parameter name")
            parameters.append(tok)
            tok = next_token(src)
            if tok == ':':
                break
            if tok != ',':
                raise SyntaxError(f"Expected ',' or ':' but got '{tok}'")
    body = _parse_expr(src)
    return LambdaExpr(parameters, body)


def read(s: str):
    """Tokenize the string and parse exactly one expression from it."""
    src = Buffer(tokenize(s))
    expr = _parse_expr(src)
    leftover = src.current()
    if leftover is not None:
        raise SyntaxError(f"Unexpected token '{leftover}'")
    return expr
