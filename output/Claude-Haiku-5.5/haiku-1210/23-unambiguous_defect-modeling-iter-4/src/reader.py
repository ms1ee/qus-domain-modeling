"""Lexical and syntactic analysis for PyCombinator.

Tokens are returned as Python numbers for numeral literals and as
strings for every other token (identifiers, keywords and delimiters).
"""

import re

from src.buffer import Buffer
from src.expr import CallExpr, LambdaExpr, Literal, Name

WHITESPACE = " \t\r\n\f\v"
DELIMITERS = ("(", ")", ",", ":")
KEYWORDS = ("lambda",)

NUMERAL_RE = re.compile(r"[+-]?(?:[0-9]+\.?[0-9]*|\.[0-9]+)(?:[eE][+-]?[0-9]+)?")
INT_RE = re.compile(r"[+-]?[0-9]+")


def _is_digit(c):
    return "0" <= c <= "9"


def _is_word(c):
    return (
        c == "_"
        or "a" <= c <= "z"
        or "A" <= c <= "Z"
        or "0" <= c <= "9"
    )


def _to_number(text):
    if INT_RE.fullmatch(text):
        return int(text)
    return float(text)


def tokenize(s):
    """Split source text into tokens.

    Numeral tokens are returned as Python int/float values; every other
    token is returned as a str.
    """
    tokens = []
    i = 0
    n = len(s)
    while i < n:
        c = s[i]
        if c in WHITESPACE:
            i += 1
            continue
        if c in DELIMITERS:
            tokens.append(c)
            i += 1
            continue
        starts_numeral = (
            _is_digit(c)
            or c == "."
            or (c in "+-" and i + 1 < n and (_is_digit(s[i + 1]) or s[i + 1] == "."))
        )
        if starts_numeral:
            j = i + 1 if c in "+-" else i
            while j < n:
                ch = s[j]
                if _is_word(ch) or ch == ".":
                    j += 1
                elif ch in "+-" and s[j - 1] in "eE":
                    j += 1
                else:
                    break
            text = s[i:j]
            if not NUMERAL_RE.fullmatch(text):
                raise SyntaxError(f"'{text}' is not a numeral")
            tokens.append(_to_number(text))
            i = j
            continue
        if c == "_" or ("a" <= c <= "z") or ("A" <= c <= "Z"):
            j = i + 1
            while j < n and _is_word(s[j]):
                j += 1
            tokens.append(s[i:j])
            i = j
            continue
        raise SyntaxError(f"'{c}' is not a token")
    return tokens


def next_token(src: Buffer):
    """Consume and return the next token of the buffer.

    Raises SyntaxError("Incomplete expression") if no tokens remain.
    """
    if not src.has_more():
        raise SyntaxError("Incomplete expression")
    return src.pop()


def _is_name(tok):
    return isinstance(tok, str) and tok not in DELIMITERS and tok not in KEYWORDS


def _expect(src, expected):
    tok = src.current()
    if tok is None:
        raise SyntaxError("Incomplete expression")
    if tok != expected:
        raise SyntaxError(f"Unexpected '{tok}', expected '{expected}'")
    src.pop()


def _parse_expr(src):
    tok = src.current()
    if tok is None:
        raise SyntaxError("Incomplete expression")
    if tok == "lambda":
        return _parse_lambda(src)
    return _parse_call(src)


def _parse_lambda(src):
    next_token(src)  # consume 'lambda'
    params = []
    tok = src.current()
    if tok is None:
        raise SyntaxError("Incomplete expression")
    if tok != ":":
        while True:
            tok = next_token(src)
            if not _is_name(tok):
                raise SyntaxError(f"Unexpected '{tok}', expected a parameter name")
            params.append(tok)
            nxt = src.current()
            if nxt is None:
                raise SyntaxError("Incomplete expression")
            if nxt == ",":
                src.pop()
                continue
            break
    _expect(src, ":")
    body = _parse_expr(src)
    return LambdaExpr(params, body)


def _parse_call(src):
    expr = _parse_primary(src)
    while src.current() == "(":
        src.pop()  # consume '('
        operands = []
        tok = src.current()
        if tok is None:
            raise SyntaxError("Incomplete expression")
        if tok == ")":
            src.pop()
        else:
            while True:
                operands.append(_parse_expr(src))
                tok = src.current()
                if tok is None:
                    raise SyntaxError("Incomplete expression")
                if tok == ",":
                    src.pop()
                    continue
                if tok == ")":
                    src.pop()
                    break
                raise SyntaxError(f"Unexpected '{tok}' in argument list")
        expr = CallExpr(expr, operands)
    return expr


def _parse_primary(src):
    tok = next_token(src)
    if isinstance(tok, (int, float)):
        return Literal(tok)
    if tok == "(":
        expr = _parse_expr(src)
        _expect(src, ")")
        return expr
    if _is_name(tok):
        return Name(tok)
    raise SyntaxError(f"Unexpected '{tok}'")


def read(s: str):
    """Tokenize the string and parse exactly one expression from it."""
    src = Buffer(tokenize(s))
    if not src.has_more():
        raise SyntaxError("Incomplete expression")
    expr = _parse_expr(src)
    if src.has_more():
        raise SyntaxError(f"Unexpected '{src.current()}' after expression")
    return expr
