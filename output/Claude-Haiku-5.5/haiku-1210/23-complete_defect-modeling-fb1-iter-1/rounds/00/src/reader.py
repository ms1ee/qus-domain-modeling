"""Lexical and syntactic analysis for PyCombinator."""

import re

from src.buffer import Buffer
from src.expr import CallExpr, LambdaExpr, Literal, Name

_DELIMITERS = ("(", ")", ",", ":")
_KEYWORDS = ("lambda",)
_NUMERAL_RE = re.compile(r"[0-9]+\.?[0-9]*|\.[0-9]+(?:[eE][+-]?[0-9]+)?|[0-9]+(?:\.[0-9]*)?[eE][+-]?[0-9]+")
_NAME_RE = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")


def _is_ident_start(c):
    return c == "_" or ("a" <= c <= "z") or ("A" <= c <= "Z")


def _is_ident_char(c):
    return _is_ident_start(c) or ("0" <= c <= "9")


def _is_digit(c):
    return "0" <= c <= "9"


def _to_number(text):
    if _NUMERAL_RE.fullmatch(text) is None:
        raise SyntaxError(f"'{text}' is not a numeral")
    if any(ch in text for ch in ".eE"):
        return float(text)
    return int(text)


def tokenize(s):
    """Convert a string into a list of tokens.

    Numerals become Python numbers; every other token becomes a str.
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
        if _is_ident_start(c):
            j = i + 1
            while j < n and _is_ident_char(s[j]):
                j += 1
            tokens.append(s[i:j])
            i = j
            continue
        if _is_digit(c) or c == ".":
            j = i
            while j < n:
                ch = s[j]
                if _is_ident_char(ch) or ch == ".":
                    j += 1
                elif ch in "+-" and j > i and s[j - 1] in "eE":
                    j += 1
                else:
                    break
            tokens.append(_to_number(s[i:j]))
            i = j
            continue
        raise SyntaxError(f"'{c}' is not a token")
    return tokens


def next_token(src: Buffer):
    """Consume and return the next token from the buffer."""
    if not src.has_more():
        raise SyntaxError("Incomplete expression")
    return src.pop()


def _is_numeral(tok):
    return isinstance(tok, (int, float)) and not isinstance(tok, bool)


def _is_name(tok):
    return (
        isinstance(tok, str)
        and tok not in _KEYWORDS
        and _NAME_RE.fullmatch(tok) is not None
    )


def _unexpected(tok):
    raise SyntaxError(f"Unexpected token '{tok}'")


def _parse_expression(src):
    tok = next_token(src)
    if _is_numeral(tok):
        expr = Literal(tok)
    elif tok == "lambda":
        expr = _parse_lambda(src)
    elif tok == "(":
        expr = _parse_expression(src)
        closing = next_token(src)
        if closing != ")":
            _unexpected(closing)
    elif _is_name(tok):
        expr = Name(tok)
    else:
        _unexpected(tok)
    while src.current() == "(":
        src.pop()
        operands = _parse_operands(src)
        expr = CallExpr(expr, operands)
    return expr


def _parse_operands(src):
    operands = []
    if src.current() == ")":
        src.pop()
        return operands
    while True:
        operands.append(_parse_expression(src))
        tok = next_token(src)
        if tok == ")":
            return operands
        if tok != ",":
            _unexpected(tok)


def _parse_lambda(src):
    parameters = []
    if src.current() == ":":
        src.pop()
    else:
        while True:
            tok = next_token(src)
            if not _is_name(tok):
                _unexpected(tok)
            parameters.append(tok)
            tok = next_token(src)
            if tok == ":":
                break
            if tok != ",":
                _unexpected(tok)
    body = _parse_expression(src)
    return LambdaExpr(parameters, body)


def read(s: str):
    """Tokenize the string and parse exactly one expression."""
    src = Buffer(tokenize(s))
    if not src.has_more():
        raise SyntaxError("Incomplete expression")
    expr = _parse_expression(src)
    if src.has_more():
        _unexpected(src.current())
    return expr
