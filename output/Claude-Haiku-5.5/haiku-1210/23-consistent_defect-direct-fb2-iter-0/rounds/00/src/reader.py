"""Lexical and syntactic analysis for PyCombinator."""

import re

from src.buffer import Buffer
from src.expr import Literal, Name, CallExpr, LambdaExpr

DELIMITERS = frozenset({"(", ")", ",", ":"})
KEYWORDS = frozenset({"lambda", "fn"})
WHITESPACE = frozenset(" \t\r\n\f\v")
DIGITS = "0123456789"

_NUMERAL_RE = re.compile(r"-?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)")


def _is_name_char(c):
    return c == "_" or c.isalnum()


def _parse_numeral(text):
    if not _NUMERAL_RE.fullmatch(text):
        raise SyntaxError(f"'{text}' is not a numeral")
    if "." in text:
        return float(text)
    return int(text)


def tokenize(s):
    """Split a string into tokens.

    Numeral tokens are Python numbers; every other token is a str.
    """
    tokens = []
    i = 0
    n = len(s)
    while i < n:
        c = s[i]
        if c in WHITESPACE:
            i += 1
        elif c in DELIMITERS:
            tokens.append(c)
            i += 1
        elif c == "_" or c.isalpha():
            j = i
            while j < n and _is_name_char(s[j]):
                j += 1
            tokens.append(s[i:j])
            i = j
        elif c in DIGITS or c in "-.":
            j = i + 1
            while j < n and (_is_name_char(s[j]) or s[j] == "."):
                j += 1
            tokens.append(_parse_numeral(s[i:j]))
            i = j
        else:
            raise SyntaxError(f"'{c}' is not a token")
    return tokens


def next_token(src):
    """Consume and return the next token of the buffer."""
    if not src.has_more():
        raise SyntaxError("Incomplete expression")
    return src.pop()


def _peek_required(src):
    token = src.current()
    if token is None:
        raise SyntaxError("Incomplete expression")
    return token


def _expect(src, symbol):
    token = next_token(src)
    if token != symbol:
        raise SyntaxError(f"Expected '{symbol}' but got '{token}'")


def _is_name(token):
    return isinstance(token, str) and token not in DELIMITERS and token not in KEYWORDS


def _is_keyword(token):
    return isinstance(token, str) and token in KEYWORDS


def _parse_expr(src):
    token = _peek_required(src)
    if _is_keyword(token):
        return _parse_lambda(src)
    return _parse_primary(src)


def _parse_lambda(src):
    next_token(src)  # 'lambda' or 'fn'
    parameters = []
    if _peek_required(src) != ":":
        while True:
            token = next_token(src)
            if not _is_name(token):
                raise SyntaxError(f"'{token}' is not a valid parameter name")
            parameters.append(token)
            if _peek_required(src) == ",":
                next_token(src)
                continue
            break
    _expect(src, ":")
    body = _parse_expr(src)
    return LambdaExpr(parameters, body)


def _parse_primary(src):
    expr = _parse_atom(src)
    while src.current() == "(":
        next_token(src)
        operands = []
        if src.current() != ")":
            while True:
                operands.append(_parse_expr(src))
                if _peek_required(src) == ",":
                    next_token(src)
                    continue
                break
        _expect(src, ")")
        expr = CallExpr(expr, operands)
    return expr


def _parse_atom(src):
    token = next_token(src)
    if isinstance(token, (int, float)):
        return Literal(token)
    if token == "(":
        expr = _parse_expr(src)
        _expect(src, ")")
        return expr
    if _is_name(token):
        return Name(token)
    raise SyntaxError(f"Unexpected token '{token}'")


def read(s):
    """Tokenize the string and parse exactly one expression."""
    src = Buffer(tokenize(s))
    expr = _parse_expr(src)
    if src.has_more():
        raise SyntaxError(f"Unexpected token '{src.current()}'")
    return expr
