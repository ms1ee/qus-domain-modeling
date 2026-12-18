"""Lexical and syntactic analysis for PyCombinator.

Numeric tokens are returned as Python numbers (int or float); every other
token is returned as a str (delimiter, keyword, or identifier).

Syntax (Python-style calls):
    expr      := atom ( '(' [ expr { ',' expr } [','] ] ')' )*
    atom      := NUMBER | NAME | '(' expr ')' | 'lambda' [ params ] ':' expr
    params    := NAME { ',' NAME }
"""

import re

from src.buffer import Buffer
from src.expr import Literal, Name, CallExpr, LambdaExpr

DELIMITERS = ('(', ')', ',', ':')
KEYWORDS = ('lambda',)

_WHITESPACE = ' \t\r\n\f\v'
_INT_RE = re.compile(r'-?[0-9]+')
_FLOAT_RE = re.compile(r'-?(?:[0-9]+\.[0-9]*|\.[0-9]+|[0-9]+)(?:[eE][+-]?[0-9]+)?')


def _is_digit(c):
    return '0' <= c <= '9'


def _is_ident_start(c):
    return c == '_' or ('a' <= c <= 'z') or ('A' <= c <= 'Z')


def _is_ident_char(c):
    return _is_ident_start(c) or _is_digit(c)


def _starts_numeral(s, i):
    """Return True if a numeral token starts at position i of s."""
    n = len(s)
    c = s[i]
    nxt = s[i + 1] if i + 1 < n else ''
    if _is_digit(c):
        return True
    if c == '-' and (_is_digit(nxt) or nxt == '.'):
        return True
    if c == '.' and _is_digit(nxt):
        return True
    return False


def _scan_numeral_end(s, i):
    """Return the end index (exclusive) of the numeral-like run starting at i."""
    n = len(s)
    j = i
    if s[j] == '-':
        j += 1
    while j < n:
        ch = s[j]
        if ch.isalnum() or ch in '._':
            j += 1
        elif ch in '+-' and j > i and s[j - 1] in 'eE':
            j += 1
        else:
            break
    return j


def _to_numeral(text):
    if _INT_RE.fullmatch(text):
        return int(text)
    if _FLOAT_RE.fullmatch(text):
        return float(text)
    raise SyntaxError(f"'{text}' is not a numeral")


def tokenize(s):
    """Convert a source string into a list of tokens."""
    tokens = []
    i = 0
    n = len(s)
    while i < n:
        c = s[i]
        if c in _WHITESPACE:
            i += 1
        elif c in DELIMITERS:
            tokens.append(c)
            i += 1
        elif _starts_numeral(s, i):
            j = _scan_numeral_end(s, i)
            tokens.append(_to_numeral(s[i:j]))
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
    """Consume and return the next token of the buffer.

    Raises SyntaxError("Incomplete expression") if no tokens remain.
    """
    if not src.has_more():
        raise SyntaxError("Incomplete expression")
    return src.pop()


def _is_identifier(token):
    return (isinstance(token, str)
            and token not in DELIMITERS
            and token not in KEYWORDS)


def _expect(src: Buffer, expected):
    token = next_token(src)
    if token != expected:
        raise SyntaxError(f"Unexpected token '{token}'")


def _read_arguments(src: Buffer):
    """Parse call arguments; the opening '(' has already been consumed."""
    args = []
    if src.has_more() and src.current() == ')':
        src.pop()
        return args
    while True:
        args.append(_read_expr(src))
        token = next_token(src)
        if token == ')':
            return args
        if token == ',':
            if src.has_more() and src.current() == ')':
                src.pop()
                return args
            continue
        raise SyntaxError(f"Unexpected token '{token}'")


def _read_lambda(src: Buffer):
    """Parse a lambda expression; the 'lambda' keyword has already been consumed."""
    parameters = []
    if src.has_more() and src.current() == ':':
        src.pop()
    else:
        while True:
            token = next_token(src)
            if not _is_identifier(token):
                raise SyntaxError(f"Unexpected token '{token}' in lambda parameters")
            parameters.append(token)
            token = next_token(src)
            if token == ':':
                break
            if token == ',':
                continue
            raise SyntaxError(f"Unexpected token '{token}' in lambda parameters")
    body = _read_expr(src)
    return LambdaExpr(parameters, body)


def _read_atom(src: Buffer):
    token = next_token(src)
    if isinstance(token, (int, float)):
        return Literal(token)
    if token == '(':
        expr = _read_expr(src)
        _expect(src, ')')
        return expr
    if token == 'lambda':
        return _read_lambda(src)
    if _is_identifier(token):
        return Name(token)
    raise SyntaxError(f"Unexpected token '{token}'")


def _read_expr(src: Buffer):
    expr = _read_atom(src)
    while src.has_more() and src.current() == '(':
        src.pop()
        operands = _read_arguments(src)
        expr = CallExpr(expr, operands)
    return expr


def read(s: str):
    """Tokenize the string and parse exactly one expression from it."""
    tokens = tokenize(s)
    src = Buffer(tokens)
    expr = _read_expr(src)
    if src.has_more():
        raise SyntaxError(f"Unexpected token '{src.current()}' after expression")
    return expr
