"""Lexical and syntax analysis for PyCombinator."""

import re

from src.buffer import Buffer
from src.expr import Literal, Name, CallExpr, LambdaExpr

_PUNCT = {'(', ')', ',', ':'}
_KEYWORDS = {'lambda'}

_INT_RE = re.compile(r'-?\d+\Z')
_FLOAT_RE = re.compile(r'-?(\d+\.\d*|\.\d+)\Z')


def _is(tok, text):
    return isinstance(tok, str) and tok == text


def _is_ident(tok):
    return isinstance(tok, str) and tok not in _PUNCT and tok not in _KEYWORDS


def _unexpected(tok):
    return SyntaxError(f"Unexpected token '{tok}'")


def tokenize(s):
    """Convert a string into a list of tokens.

    Numerals become Python numbers (int or float); every other token is a str.
    """
    tokens = []
    i = 0
    n = len(s)
    while i < n:
        c = s[i]
        if c.isspace():
            i += 1
            continue
        if c in '(),:':
            tokens.append(c)
            i += 1
            continue
        if c.isalpha() or c == '_':
            j = i
            while j < n and (s[j].isalnum() or s[j] == '_'):
                j += 1
            tokens.append(s[i:j])
            i = j
            continue
        starts_numeral = c.isdigit() or (
            c in '-.' and i + 1 < n and (s[i + 1].isdigit() or s[i + 1] == '.')
        )
        if starts_numeral:
            j = i + 1 if c == '-' else i
            while j < n and (s[j].isalnum() or s[j] in '._'):
                j += 1
            text = s[i:j]
            if _INT_RE.match(text):
                tokens.append(int(text))
            elif _FLOAT_RE.match(text):
                tokens.append(float(text))
            else:
                raise SyntaxError(f"'{text}' is not a numeral")
            i = j
            continue
        raise SyntaxError(f"'{c}' is not a token")
    return tokens


def next_token(src: Buffer):
    """Consume and return the next token of the buffer, or None at the end."""
    return src.pop()


def _expr(src: Buffer):
    expr = _primary(src)
    while _is(src.current(), '('):
        next_token(src)  # consume '('
        operands = []
        if src.current() is None:
            raise SyntaxError("Incomplete expression")
        if _is(src.current(), ')'):
            next_token(src)
        else:
            while True:
                operands.append(_expr(src))
                tok = next_token(src)
                if tok is None:
                    raise SyntaxError("Incomplete expression")
                if _is(tok, ')'):
                    break
                if not _is(tok, ','):
                    raise _unexpected(tok)
        expr = CallExpr(expr, operands)
    return expr


def _primary(src: Buffer):
    tok = next_token(src)
    if tok is None:
        raise SyntaxError("Incomplete expression")
    if isinstance(tok, (int, float)):
        return Literal(tok)
    if _is(tok, '('):
        inner = _expr(src)
        closing = next_token(src)
        if closing is None:
            raise SyntaxError("Incomplete expression")
        if not _is(closing, ')'):
            raise _unexpected(closing)
        return inner
    if _is(tok, 'lambda'):
        return _lambda(src)
    if _is_ident(tok):
        return Name(tok)
    raise _unexpected(tok)


def _lambda(src: Buffer):
    params = []
    while True:
        t = src.current()
        if t is None:
            raise SyntaxError("Incomplete expression")
        if _is(t, ':'):
            break
        t = next_token(src)
        if not _is_ident(t):
            raise _unexpected(t)
        params.append(t)
        t = src.current()
        if t is None:
            raise SyntaxError("Incomplete expression")
        if _is(t, ','):
            next_token(src)
        elif _is(t, ':'):
            continue
        else:
            raise _unexpected(t)
    next_token(src)  # consume ':'
    body = _expr(src)
    return LambdaExpr(params, body)


def read(s: str):
    """Tokenize the string and parse exactly one expression from it."""
    src = Buffer(tokenize(s))
    if src.current() is None:
        raise SyntaxError("Incomplete expression")
    expr = _expr(src)
    if src.current() is not None:
        raise _unexpected(src.current())
    return expr
