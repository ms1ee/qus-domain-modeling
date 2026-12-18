"""Lexical analysis (tokenize) and syntactic analysis (read) for PyCombinator."""

import re
import string

from src.buffer import Buffer
from src.expr import CallExpr, LambdaExpr, Literal, Name

_PUNCTUATION = "(),:"
_KEYWORDS = ("lambda",)
_DIGITS = "0123456789"
_IDENT_START = string.ascii_letters + "_"
_IDENT_PART = _IDENT_START + _DIGITS
_NUMERAL_RE = re.compile(r"-?[0-9]+(\.[0-9]+)?")


def _parse_numeral(text):
    if not _NUMERAL_RE.fullmatch(text):
        raise SyntaxError(f"'{text}' is not a numeral")
    if "." in text:
        return float(text)
    return int(text)


def tokenize(s):
    """Split a string into tokens.

    Numerals become Python numbers; every other token becomes a str.
    Whitespace is skipped.
    """
    tokens = []
    i = 0
    n = len(s)
    while i < n:
        c = s[i]
        if c.isspace():
            i += 1
            continue
        if c in _PUNCTUATION:
            tokens.append(c)
            i += 1
            continue
        if c in _DIGITS or (c == "-" and i + 1 < n and s[i + 1] in _DIGITS):
            j = i + 1
            while j < n and (s[j] in _IDENT_PART or s[j] == "."):
                j += 1
            tokens.append(_parse_numeral(s[i:j]))
            i = j
            continue
        if c in _IDENT_START:
            j = i + 1
            while j < n and s[j] in _IDENT_PART:
                j += 1
            tokens.append(s[i:j])
            i = j
            continue
        raise SyntaxError(f"'{c}' is not a token")
    return tokens


def next_token(src: Buffer):
    """Consume and return the next token of the buffer.

    Raises SyntaxError("Incomplete expression") when no tokens remain.
    """
    if not src.has_more():
        raise SyntaxError("Incomplete expression")
    return src.pop()


def _is_punct(token, symbol):
    return isinstance(token, str) and token == symbol


def _is_identifier(token):
    return (
        isinstance(token, str)
        and token not in _KEYWORDS
        and token not in tuple(_PUNCTUATION)
        and len(token) > 0
        and token[0] in _IDENT_START
    )


def _expect(src, symbol):
    token = next_token(src)
    if not _is_punct(token, symbol):
        raise SyntaxError(f"Unexpected '{token}', expected '{symbol}'")


def _read_expr(src):
    expr = _read_primary(src)
    # Postfix call syntax: primary(arg, ...), possibly repeated.
    while _is_punct(src.current(), "("):
        next_token(src)
        operands = []
        if not _is_punct(src.current(), ")"):
            while True:
                operands.append(_read_expr(src))
                if _is_punct(src.current(), ","):
                    next_token(src)
                    continue
                break
        _expect(src, ")")
        expr = CallExpr(expr, operands)
    return expr


def _read_primary(src):
    token = next_token(src)
    if isinstance(token, (int, float)) and not isinstance(token, bool):
        return Literal(token)
    if _is_punct(token, "("):
        expr = _read_expr(src)
        _expect(src, ")")
        return expr
    if _is_punct(token, "lambda"):
        return _read_lambda(src)
    if _is_identifier(token):
        return Name(token)
    raise SyntaxError(f"Unexpected '{token}'")


def _read_lambda(src):
    parameters = []
    if not _is_punct(src.current(), ":"):
        while True:
            token = next_token(src)
            if not _is_identifier(token):
                raise SyntaxError(f"Unexpected '{token}', expected a parameter name")
            parameters.append(token)
            if _is_punct(src.current(), ","):
                next_token(src)
                continue
            break
    _expect(src, ":")
    body = _read_expr(src)
    return LambdaExpr(parameters, body)


def read(s: str):
    """Tokenize the string and parse exactly one expression from it."""
    src = Buffer(tokenize(s))
    expr = _read_expr(src)
    if src.has_more():
        raise SyntaxError(f"Unexpected '{src.current()}' after expression")
    return expr
