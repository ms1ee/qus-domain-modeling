"""Lexer and parser for PyCombinator."""
import string

from src.buffer import Buffer
from src.expr import Literal, Name, CallExpr, LambdaExpr

DIGITS = string.digits
NAME_START = string.ascii_letters + "_"
NAME_PART = NAME_START + DIGITS
WHITESPACE = " \t\r\n\f\v"
DELIMITERS = "(),:"
KEYWORD_LAMBDA = "lambda"


def _scan_numeral(s, i):
    """Return the end index of a numeral starting at index i."""
    n = len(s)
    while i < n and s[i] in DIGITS:
        i += 1
    if i < n and s[i] == ".":
        i += 1
        while i < n and s[i] in DIGITS:
            i += 1
    if i < n and s[i] in "eE":
        j = i + 1
        if j < n and s[j] in "+-":
            j += 1
        if j < n and s[j] in DIGITS:
            i = j
            while i < n and s[i] in DIGITS:
                i += 1
    # Consume any trailing malformed characters so they are reported.
    while i < n and (s[i] in NAME_PART or s[i] == "."):
        i += 1
    return i


def _to_numeral(text):
    """Convert numeral text to a Python int or float."""
    try:
        return int(text)
    except ValueError:
        pass
    try:
        return float(text)
    except ValueError:
        raise SyntaxError(f"'{text}' is not a numeral")


def tokenize(s):
    """Split source text into tokens.

    Numerals become Python numbers; every other token is a str.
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
        if c in DIGITS or (c == "." and i + 1 < n and s[i + 1] in DIGITS):
            start = i
            i = _scan_numeral(s, i)
            tokens.append(_to_numeral(s[start:i]))
            continue
        if c in NAME_START:
            start = i
            while i < n and s[i] in NAME_PART:
                i += 1
            tokens.append(s[start:i])
            continue
        raise SyntaxError(f"'{c}' is not a token")
    return tokens


def next_token(src: Buffer):
    """Consume and return the current token of the buffer."""
    tok = src.current()
    if tok is None:
        raise SyntaxError("Incomplete expression")
    src.advance()
    return tok


def _is_name(tok):
    return (
        isinstance(tok, str)
        and len(tok) > 0
        and tok[0] in NAME_START
        and tok != KEYWORD_LAMBDA
    )


def _is_number(tok):
    return isinstance(tok, (int, float)) and not isinstance(tok, bool)


def _require_current(src):
    tok = src.current()
    if tok is None:
        raise SyntaxError("Incomplete expression")
    return tok


def _parse_expr(src: Buffer):
    tok = _require_current(src)
    if isinstance(tok, str) and tok == KEYWORD_LAMBDA:
        return _parse_lambda(src)
    return _parse_call(src)


def _parse_lambda(src: Buffer):
    next_token(src)  # consume 'lambda'
    params = []
    tok = _require_current(src)
    while tok != ":":
        if not _is_name(tok):
            raise SyntaxError(f"'{tok}' is not a parameter name")
        if tok in params:
            raise SyntaxError(f"duplicate parameter '{tok}'")
        params.append(tok)
        next_token(src)
        tok = _require_current(src)
        if tok == ",":
            next_token(src)
            tok = _require_current(src)
        elif tok != ":":
            raise SyntaxError(f"Unexpected token '{tok}'")
    next_token(src)  # consume ':'
    body = _parse_expr(src)
    return LambdaExpr(params, body)


def _parse_call(src: Buffer):
    expr = _parse_atom(src)
    while src.current() == "(":
        next_token(src)  # consume '('
        operands = []
        tok = _require_current(src)
        if tok != ")":
            operands.append(_parse_expr(src))
            while src.current() == ",":
                next_token(src)
                operands.append(_parse_expr(src))
        close = next_token(src)
        if close != ")":
            raise SyntaxError(f"Unexpected token '{close}'")
        expr = CallExpr(expr, operands)
    return expr


def _parse_atom(src: Buffer):
    tok = _require_current(src)
    if _is_number(tok):
        next_token(src)
        return Literal(tok)
    if tok == "(":
        next_token(src)
        _require_current(src)
        expr = _parse_expr(src)
        close = next_token(src)
        if close != ")":
            raise SyntaxError(f"Unexpected token '{close}'")
        return expr
    if _is_name(tok):
        next_token(src)
        return Name(tok)
    raise SyntaxError(f"Unexpected token '{tok}'")


def read(s: str):
    """Tokenize the string and parse exactly one expression from it."""
    src = Buffer(tokenize(s))
    if not src.has_more():
        raise SyntaxError("Incomplete expression")
    expr = _parse_expr(src)
    if src.has_more():
        raise SyntaxError(f"Unexpected token '{src.current()}'")
    return expr
