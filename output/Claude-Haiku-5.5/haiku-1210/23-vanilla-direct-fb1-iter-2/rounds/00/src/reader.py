"""Lexical and syntactic analysis for PyCombinator."""

import re
import string

from src.buffer import Buffer
from src.expr import CallExpr, LambdaExpr, Literal, Name

_DELIMITERS = "(),:"
_DIGITS = set(string.digits)
_NAME_START = set(string.ascii_letters + "_")
_NAME_CHARS = _NAME_START | _DIGITS
_NUMERAL_CHARS = _NAME_CHARS | {"."}
_KEYWORDS = {"lambda"}

_INT_RE = re.compile(r"-?[0-9]+")
_FLOAT_RE = re.compile(r"-?(?:[0-9]+\.[0-9]*|\.[0-9]+|[0-9]+)(?:[eE][-+]?[0-9]+)?")


def _is_numeral_start(s, i):
    """Return True if position i starts a numeral."""
    c = s[i]
    nxt = s[i + 1] if i + 1 < len(s) else ""
    if c in _DIGITS:
        return True
    if c == "-":
        return nxt != "" and (nxt in _DIGITS or nxt == ".")
    if c == ".":
        return nxt != "" and nxt in _DIGITS
    return False


def _scan_numeral(s, i):
    """Return the end index of the numeral candidate starting at i."""
    n = len(s)
    j = i + 1
    while j < n:
        ch = s[j]
        if ch in _NUMERAL_CHARS:
            j += 1
        elif ch in "+-" and s[j - 1] in "eE":
            j += 1
        else:
            break
    return j


def _to_numeral(text):
    """Convert numeral text to a Python int or float."""
    if _INT_RE.fullmatch(text):
        return int(text)
    if _FLOAT_RE.fullmatch(text):
        return float(text)
    raise SyntaxError(f"'{text}' is not a numeral")


def tokenize(s):
    """Split a string into tokens.

    Numeral tokens are returned as Python numbers; every other token is a str.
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
        elif c in _NAME_START:
            j = i + 1
            while j < n and s[j] in _NAME_CHARS:
                j += 1
            tokens.append(s[i:j])
            i = j
        elif _is_numeral_start(s, i):
            j = _scan_numeral(s, i)
            tokens.append(_to_numeral(s[i:j]))
            i = j
        else:
            raise SyntaxError(f"'{c}' is not a token")
    return tokens


def next_token(src: Buffer):
    """Consume and return the next token from the buffer."""
    if not src.has_more():
        raise SyntaxError("Incomplete expression")
    return src.pop()


def _is_name(tok):
    if not isinstance(tok, str) or tok in _KEYWORDS or tok == "":
        return False
    if tok[0] not in _NAME_START:
        return False
    return all(ch in _NAME_CHARS for ch in tok)


def _expect(src, expected):
    tok = src.current()
    if tok is None:
        raise SyntaxError("Incomplete expression")
    if tok != expected:
        raise SyntaxError(f"Expected '{expected}' but found '{tok}'")
    next_token(src)


def _parse_expr(src):
    tok = src.current()
    if tok is None:
        raise SyntaxError("Incomplete expression")
    if tok == "lambda":
        return _parse_lambda(src)
    return _parse_call(src)


def _parse_lambda(src):
    next_token(src)  # consume 'lambda'
    parameters = []
    if src.current() != ":":
        while True:
            tok = next_token(src)
            if not _is_name(tok):
                raise SyntaxError(f"'{tok}' is not a valid parameter name")
            parameters.append(tok)
            if src.current() == ",":
                next_token(src)
                continue
            break
    _expect(src, ":")
    body = _parse_expr(src)
    return LambdaExpr(parameters, body)


def _parse_call(src):
    expr = _parse_primary(src)
    while src.current() == "(":
        next_token(src)
        operands = []
        if src.current() != ")":
            while True:
                operands.append(_parse_expr(src))
                if src.current() == ",":
                    next_token(src)
                    continue
                break
        _expect(src, ")")
        expr = CallExpr(expr, operands)
    return expr


def _parse_primary(src):
    tok = src.current()
    if tok is None:
        raise SyntaxError("Incomplete expression")
    if isinstance(tok, (int, float)):
        next_token(src)
        return Literal(tok)
    if tok == "(":
        next_token(src)
        expr = _parse_expr(src)
        _expect(src, ")")
        return expr
    if _is_name(tok):
        next_token(src)
        return Name(tok)
    raise SyntaxError(f"Unexpected token '{tok}'")


def read(s: str):
    """Tokenize the string and parse exactly one expression."""
    src = Buffer(tokenize(s))
    expr = _parse_expr(src)
    if src.has_more():
        raise SyntaxError(f"Unexpected token '{src.current()}' after expression")
    return expr
