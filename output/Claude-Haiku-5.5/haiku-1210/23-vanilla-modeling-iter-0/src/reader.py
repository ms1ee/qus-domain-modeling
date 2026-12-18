"""Lexical analysis and syntax analysis for PyCombinator."""

import re

from src.buffer import Buffer
from src.expr import Literal, Name, CallExpr, LambdaExpr

_NUMERAL_RE = re.compile(r'-?(?:\d+(?:\.\d*)?|\.\d+)')
_DELIMITERS = '(),:'


def _is_digit(c):
    return '0' <= c <= '9'


def _is_identifier(token):
    """Return True if the token is a name (not a number, delimiter or keyword)."""
    if not isinstance(token, str) or not token:
        return False
    if token == 'lambda':
        return False
    return token[0].isalpha() or token[0] == '_'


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
            continue
        if c in _DELIMITERS:
            tokens.append(c)
            i += 1
            continue
        if _is_digit(c) or c in '.-':
            j = i + 1
            while j < n and (s[j].isalnum() or s[j] == '.'):
                j += 1
            text = s[i:j]
            if not _NUMERAL_RE.fullmatch(text):
                raise SyntaxError(f"'{text}' is not a numeral")
            if '.' in text:
                tokens.append(float(text))
            else:
                tokens.append(int(text))
            i = j
            continue
        if c.isalpha() or c == '_':
            j = i + 1
            while j < n and (s[j].isalnum() or s[j] == '_'):
                j += 1
            tokens.append(s[i:j])
            i = j
            continue
        raise SyntaxError(f"'{c}' is not a token")
    return tokens


def next_token(src: Buffer):
    """Consume and return the next token from the buffer, or None if exhausted."""
    return src.pop()


def read(s: str):
    """Tokenize the string and parse exactly one expression from it."""
    buf = Buffer(tokenize(s))
    if not buf.has_more():
        raise SyntaxError("Incomplete expression")
    expr = _read_expr(buf)
    if buf.has_more():
        raise SyntaxError(f"Unexpected token '{buf.current()}' after expression")
    return expr


def _read_expr(src: Buffer):
    """expr := primary ( '(' [expr (',' expr)*] ')' )*"""
    expr = _read_primary(src)
    while src.current() == '(':
        next_token(src)  # consume '('
        operands = []
        if src.current() == ')':
            next_token(src)
        else:
            while True:
                operands.append(_read_expr(src))
                tok = next_token(src)
                if tok is None:
                    raise SyntaxError("Incomplete expression")
                if tok == ')':
                    break
                if tok == ',':
                    continue
                raise SyntaxError(f"Unexpected token '{tok}' in call arguments")
        expr = CallExpr(expr, operands)
    return expr


def _read_primary(src: Buffer):
    """primary := NUMBER | NAME | lambda-expr | '(' expr ')'"""
    tok = next_token(src)
    if tok is None:
        raise SyntaxError("Incomplete expression")
    if not isinstance(tok, str):
        return Literal(tok)
    if tok == '(':
        expr = _read_expr(src)
        close = next_token(src)
        if close is None:
            raise SyntaxError("Incomplete expression")
        if close != ')':
            raise SyntaxError(f"Unexpected token '{close}', expected ')'")
        return expr
    if tok == 'lambda':
        return _read_lambda(src)
    if _is_identifier(tok):
        return Name(tok)
    raise SyntaxError(f"Unexpected token '{tok}'")


def _read_lambda(src: Buffer):
    """lambda-expr := 'lambda' [NAME (',' NAME)*] ':' expr"""
    params = []
    tok = next_token(src)
    if tok is None:
        raise SyntaxError("Incomplete expression")
    if tok != ':':
        while True:
            if not _is_identifier(tok):
                raise SyntaxError(f"'{tok}' is not a valid parameter name")
            params.append(tok)
            tok = next_token(src)
            if tok is None:
                raise SyntaxError("Incomplete expression")
            if tok == ':':
                break
            if tok != ',':
                raise SyntaxError(f"Unexpected token '{tok}' in lambda parameters")
            tok = next_token(src)
            if tok is None:
                raise SyntaxError("Incomplete expression")
    body = _read_expr(src)
    return LambdaExpr(params, body)
