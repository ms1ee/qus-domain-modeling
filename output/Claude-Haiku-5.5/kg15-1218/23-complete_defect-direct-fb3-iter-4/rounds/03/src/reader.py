"""Lexical analysis (tokenize) and syntax analysis (parsing) for PyCombinator."""

import re

from src.buffer import Buffer
from src.expr import Literal, Name, CallExpr, LambdaExpr

DIGITS = "0123456789"
DELIMITERS = "(),:"
KEYWORDS = {"lambda"}

_NUMERAL_RE = re.compile(r"(?:[0-9]+\.?[0-9]*|\.[0-9]+)(?:[eE][+-]?[0-9]+)?")


def _to_numeral(text):
    """Convert numeral text into an int or float."""
    try:
        return int(text)
    except ValueError:
        return float(text)


def _scan_numeral(s, i):
    """Scan a numeral starting at index i (optionally signed).

    Returns (number, next_index). Raises SyntaxError for malformed numerals.
    """
    n = len(s)
    start = i
    if s[i] == "-":
        i += 1
    match = _NUMERAL_RE.match(s, i)
    run_end = i
    while run_end < n and (s[run_end].isalnum() or s[run_end] == "."):
        run_end += 1
    if match is None or (
        match.end() < n and (s[match.end()].isalnum() or s[match.end()] == ".")
    ):
        raise SyntaxError(f"'{s[start:run_end]}' is not a numeral")
    text = s[start:match.end()]
    return _to_numeral(text), match.end()


def _allows_sign(tokens):
    """A '-' directly before a numeral is a sign only where a value may start."""
    prev = tokens[-1] if tokens else None
    if prev is None:
        return True
    return isinstance(prev, str) and prev in ("(", ",", ":", "lambda")


def tokenize(s):
    """Split the input string into tokens.

    Numeral tokens are returned as Python numbers; every other token is a str.
    Numerals may carry a leading '-' sign where a value can begin.
    """
    tokens = []
    i = 0
    n = len(s)
    while i < n:
        c = s[i]
        if c.isspace():
            i += 1
        elif c in DELIMITERS:
            tokens.append(c)
            i += 1
        elif c in DIGITS or c == "." or (
            c == "-"
            and i + 1 < n
            and (s[i + 1] in DIGITS or s[i + 1] == ".")
            and _allows_sign(tokens)
        ):
            number, i = _scan_numeral(s, i)
            tokens.append(number)
        elif c.isalpha() or c == "_":
            j = i
            while j < n and (s[j].isalnum() or s[j] == "_"):
                j += 1
            tokens.append(s[i:j])
            i = j
        else:
            raise SyntaxError(f"'{c}' is not a token")
    return tokens


def _is_name(tok):
    return isinstance(tok, str) and tok.isidentifier() and tok not in KEYWORDS


def _expect(src, ch):
    tok = src.current()
    if tok is None:
        raise SyntaxError("Incomplete expression")
    if tok != ch:
        raise SyntaxError(f"Expected '{ch}' but found '{tok}'")
    src.pop()


def _parse_operands(src):
    """Parse call operands; the opening parenthesis has already been consumed."""
    operands = []
    if src.current() == ")":
        src.pop()
        return operands
    while True:
        operands.append(next_token(src))
        tok = src.current()
        if tok is None:
            raise SyntaxError("Incomplete expression")
        if tok == ",":
            src.pop()
            continue
        if tok == ")":
            src.pop()
            return operands
        raise SyntaxError(f"Expected ',' or ')' but found '{tok}'")


def _parse_lambda(src):
    """Parse a lambda expression; the 'lambda' keyword has already been consumed."""
    params = []
    if src.current() != ":":
        while True:
            tok = src.current()
            if tok is None:
                raise SyntaxError("Incomplete expression")
            if not _is_name(tok):
                raise SyntaxError(f"'{tok}' is not a parameter name")
            if tok in params:
                raise SyntaxError(f"Duplicate parameter '{tok}'")
            params.append(tok)
            src.pop()
            if src.current() == ",":
                src.pop()
                continue
            break
    _expect(src, ":")
    body = next_token(src)
    return LambdaExpr(params, body)


def next_token(src):
    """Parse one expression from the token buffer and return its AST."""
    tok = src.current()
    if tok is None:
        raise SyntaxError("Incomplete expression")

    if isinstance(tok, (int, float)):
        src.pop()
        expr = Literal(tok)
    elif tok == "lambda":
        src.pop()
        return _parse_lambda(src)
    elif _is_name(tok):
        src.pop()
        expr = Name(tok)
    elif tok == "(":
        src.pop()
        expr = next_token(src)
        _expect(src, ")")
    else:
        raise SyntaxError(f"Unexpected token '{tok}'")

    while src.current() == "(":
        src.pop()
        operands = _parse_operands(src)
        expr = CallExpr(expr, operands)
    return expr


def read(s):
    """Tokenize the string and parse exactly one expression from it."""
    buf = Buffer(tokenize(s))
    expr = next_token(buf)
    leftover = buf.current()
    if leftover is not None:
        raise SyntaxError(f"Unexpected token '{leftover}'")
    return expr
