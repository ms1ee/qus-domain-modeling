"""Lexical analysis (tokenize) and syntax analysis (parsing) for PyCombinator."""

import re

from src.buffer import Buffer
from src.expr import Literal, Name, CallExpr, LambdaExpr

_DELIMITERS = ("(", ")", ",", ":")
_KEYWORD = "lambda"
_NUMERAL_RE = re.compile(r"-?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?", re.ASCII)
_DIGITS = "0123456789"


def _parse_numeral(text):
    """Convert numeral text into a Python int or float."""
    if not _NUMERAL_RE.fullmatch(text):
        raise SyntaxError(f"'{text}' is not a numeral")
    if any(c in text for c in ".eE"):
        return float(text)
    return int(text)


def tokenize(s):
    """Split the input string into tokens.

    Numerals become Python numbers; every other token becomes a str.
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
        elif c in _DIGITS or c in "-.":
            j = i + 1
            while j < n and (s[j].isalnum() or s[j] in ".+-"):
                j += 1
            tokens.append(_parse_numeral(s[i:j]))
            i = j
        elif c.isalpha() or c == "_":
            j = i + 1
            while j < n and (s[j].isalnum() or s[j] == "_"):
                j += 1
            tokens.append(s[i:j])
            i = j
        else:
            raise SyntaxError(f"'{c}' is not a token")
    return tokens


def next_token(src: Buffer):
    """Consume and return the next token from the buffer."""
    if not src.has_more():
        raise SyntaxError("Incomplete expression")
    return src.pop()


def _is_identifier(tok):
    return (
        isinstance(tok, str)
        and tok not in _DELIMITERS
        and tok != _KEYWORD
        and len(tok) > 0
        and (tok[0].isalpha() or tok[0] == "_")
    )


def _is_number(tok):
    return isinstance(tok, (int, float)) and not isinstance(tok, bool)


def _unexpected(tok):
    return SyntaxError(f"Unexpected token '{tok}'")


def _parse_lambda(src):
    """Parse 'lambda [params]: body' after the keyword has been consumed."""
    params = []
    tok = next_token(src)
    if tok != ":":
        while True:
            if not _is_identifier(tok):
                raise _unexpected(tok)
            params.append(tok)
            tok = next_token(src)
            if tok == ":":
                break
            if tok != ",":
                raise _unexpected(tok)
            tok = next_token(src)
    body = _parse_expr(src)
    return LambdaExpr(params, body)


def _parse_calls(src, expr):
    """Parse any number of postfix call suffixes applied to expr."""
    while src.current() == "(":
        src.pop()
        args = []
        if src.current() == ")":
            src.pop()
        else:
            while True:
                args.append(_parse_expr(src))
                tok = next_token(src)
                if tok == ",":
                    continue
                if tok == ")":
                    break
                raise _unexpected(tok)
        expr = CallExpr(expr, args)
    return expr


def _parse_expr(src):
    """Parse one expression from the buffer."""
    tok = next_token(src)
    if tok == _KEYWORD:
        return _parse_lambda(src)
    if _is_number(tok):
        expr = Literal(tok)
    elif _is_identifier(tok):
        expr = Name(tok)
    elif tok == "(":
        expr = _parse_expr(src)
        close = next_token(src)
        if close != ")":
            raise _unexpected(close)
    else:
        raise _unexpected(tok)
    return _parse_calls(src, expr)


def read(s: str):
    """Tokenize the string and parse exactly one expression from it."""
    src = Buffer(tokenize(s))
    if not src.has_more():
        raise SyntaxError("Incomplete expression")
    expr = _parse_expr(src)
    if src.has_more():
        raise _unexpected(src.current())
    return expr
