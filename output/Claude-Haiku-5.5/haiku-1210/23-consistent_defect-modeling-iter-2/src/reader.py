"""Lexical and syntax analysis for PyCombinator."""

import re

from .buffer import Buffer
from .expr import Name, Literal, CallExpr, LambdaExpr

DIGITS = "0123456789"
DELIMITERS = "(),:"
KEYWORD = "lambda"
RESERVED = ("(", ")", ",", ":", KEYWORD)
NUMERAL_RE = re.compile(r"-?[0-9]+(\.[0-9]+)?")


def _is_number(tok):
    return isinstance(tok, (int, float)) and not isinstance(tok, bool)


def _is_name(tok):
    return isinstance(tok, str) and tok not in RESERVED


def tokenize(s):
    """Split a string into tokens.

    Numerals become Python numbers; every other token is a str.
    Raises SyntaxError for illegal characters or malformed numerals.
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
        if c in DIGITS or (c == "-" and i + 1 < n and s[i + 1] in DIGITS):
            j = i + 1
            while j < n and (s[j] in DIGITS or s[j].isascii() and s[j].isalpha()
                             or s[j] in "._"):
                j += 1
            lexeme = s[i:j]
            if not NUMERAL_RE.fullmatch(lexeme):
                raise SyntaxError(f"'{lexeme}' is not a numeral")
            if "." in lexeme:
                tokens.append(float(lexeme))
            else:
                tokens.append(int(lexeme))
            i = j
            continue
        if (c.isascii() and c.isalpha()) or c == "_":
            j = i + 1
            while j < n and ((s[j].isascii() and s[j].isalnum()) or s[j] == "_"):
                j += 1
            tokens.append(s[i:j])
            i = j
            continue
        raise SyntaxError(f"'{c}' is not a token")
    return tokens


def next_token(src: Buffer):
    """Consume and return the next token from the buffer.

    Raises SyntaxError('Incomplete expression') if no tokens remain.
    """
    tok = src.pop()
    if tok is None:
        raise SyntaxError("Incomplete expression")
    return tok


def _parse_expr(src: Buffer):
    """expression := primary ( '(' [expression (',' expression)*] ')' )*"""
    expr = _parse_primary(src)
    while src.current() == "(":
        src.pop()
        operands = []
        if src.current() == ")":
            src.pop()
        else:
            while True:
                operands.append(_parse_expr(src))
                tok = next_token(src)
                if tok == ",":
                    continue
                if tok == ")":
                    break
                raise SyntaxError(f"Expected ',' or ')' but got '{tok}'")
        expr = CallExpr(expr, operands)
    return expr


def _parse_primary(src: Buffer):
    tok = next_token(src)
    if _is_number(tok):
        return Literal(tok)
    if tok == "(":
        expr = _parse_expr(src)
        close = next_token(src)
        if close != ")":
            raise SyntaxError(f"Expected ')' but got '{close}'")
        return expr
    if tok == KEYWORD:
        params = []
        if src.current() == ":":
            src.pop()
        else:
            while True:
                param = next_token(src)
                if not _is_name(param):
                    raise SyntaxError(f"'{param}' is not a valid parameter name")
                params.append(param)
                sep = next_token(src)
                if sep == ":":
                    break
                if sep != ",":
                    raise SyntaxError(f"Expected ',' or ':' in lambda but got '{sep}'")
        body = _parse_expr(src)
        return LambdaExpr(params, body)
    if _is_name(tok):
        return Name(tok)
    raise SyntaxError(f"Unexpected token '{tok}'")


def read(s: str):
    """Tokenize the string and parse exactly one expression."""
    src = Buffer(tokenize(s))
    if not src.has_more():
        raise SyntaxError("Incomplete expression")
    expr = _parse_expr(src)
    if src.has_more():
        raise SyntaxError(f"Unexpected token '{src.current()}'")
    return expr
