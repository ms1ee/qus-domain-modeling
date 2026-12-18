"""Lexical analysis and syntax analysis for PyCombinator.

tokenize() converts source text into a list of tokens: numerals become
Python numbers (int or float), every other token becomes a str.
read() tokenizes the text and parses one expression; trailing tokens are
ignored. read_strict() additionally rejects trailing tokens.
"""

import re

from src.buffer import Buffer
from src.expr import Literal, Name, CallExpr, LambdaExpr

_WHITESPACE = " \t\r\n\f\v"
_DELIMITERS = "(),:"
_OPERATORS = frozenset("+-*/%")
_KEYWORD_LAMBDA = "lambda"

_INT_RE = re.compile(r"[+-]?[0-9]+")
_FLOAT_RE = re.compile(r"[+-]?(?:[0-9]+\.[0-9]*|\.[0-9]+|[0-9]+)(?:[eE][+-]?[0-9]+)?")


def _is_digit(ch):
    return "0" <= ch <= "9"


def _is_ident_start(ch):
    return ch == "_" or ("a" <= ch <= "z") or ("A" <= ch <= "Z")


def _is_ident_char(ch):
    return _is_ident_start(ch) or _is_digit(ch)


def _scan_numeral(s, start):
    """Return the end index of a numeral-like lexeme beginning at start."""
    j = start
    n = len(s)
    while j < n:
        ch = s[j]
        if _is_ident_char(ch) or ch == ".":
            j += 1
        elif ch in "+-" and j > start and s[j - 1] in "eE":
            j += 1
        else:
            break
    return j


def _to_numeral(lexeme):
    """Convert a numeral lexeme into a Python number, or raise SyntaxError."""
    if _INT_RE.fullmatch(lexeme):
        return int(lexeme)
    if _FLOAT_RE.fullmatch(lexeme):
        return float(lexeme)
    raise SyntaxError(f"'{lexeme}' is not a numeral")


def _sign_allowed_before(prev):
    """A sign starts a signed numeral only where a value is expected."""
    if prev is None:
        return True
    if isinstance(prev, str):
        return prev in ("(", ",", ":") or prev in _OPERATORS
    return False


def tokenize(s):
    """Split source text into tokens.

    Numerals are returned as Python numbers; every other token as str.
    Raises SyntaxError for characters that cannot start any token and
    for malformed numerals.
    """
    tokens = []
    i = 0
    n = len(s)
    while i < n:
        c = s[i]
        if c in _WHITESPACE:
            i += 1
            continue
        if c in "+-" and i + 1 < n and (
            _is_digit(s[i + 1])
            or (s[i + 1] == "." and i + 2 < n and _is_digit(s[i + 2]))
        ) and _sign_allowed_before(tokens[-1] if tokens else None):
            j = _scan_numeral(s, i + 1)
            tokens.append(_to_numeral(s[i:j]))
            i = j
            continue
        if c in _DELIMITERS or c in _OPERATORS:
            tokens.append(c)
            i += 1
            continue
        if _is_digit(c) or (c == "." and i + 1 < n and _is_digit(s[i + 1])):
            j = _scan_numeral(s, i)
            tokens.append(_to_numeral(s[i:j]))
            i = j
            continue
        if _is_ident_start(c):
            j = i + 1
            while j < n and _is_ident_char(s[j]):
                j += 1
            tokens.append(s[i:j])
            i = j
            continue
        raise SyntaxError(f"'{c}' is not a token")
    return tokens


def next_token(src: Buffer):
    """Consume and return the next token of the buffer."""
    if src.is_empty():
        raise SyntaxError("Incomplete expression")
    return src.pop()


def _is_number_token(tok):
    return isinstance(tok, (int, float)) and not isinstance(tok, bool)


def _is_identifier(tok):
    return isinstance(tok, str) and tok.isidentifier() and tok != _KEYWORD_LAMBDA


def _is_operator(tok):
    return isinstance(tok, str) and tok in _OPERATORS


def _parse_expr(src):
    """expr := primary ( '(' operands ')' )*"""
    expr = _parse_primary(src)
    while src.current() == "(":
        src.pop()
        operands = _parse_operands(src)
        expr = CallExpr(expr, operands)
    return expr


def _parse_primary(src):
    tok = next_token(src)
    if _is_number_token(tok):
        return Literal(tok)
    if tok == "(":
        expr = _parse_expr(src)
        closing = next_token(src)
        if closing != ")":
            raise SyntaxError(f"Expected ')' but found '{closing}'")
        return expr
    if tok == _KEYWORD_LAMBDA:
        return _parse_lambda(src)
    if _is_identifier(tok) or _is_operator(tok):
        return Name(tok)
    raise SyntaxError(f"Unexpected token '{tok}'")


def _parse_lambda(src):
    """Parse 'lambda [params]: body' after the 'lambda' keyword."""
    params = []
    tok = next_token(src)
    if tok != ":":
        while True:
            if not _is_identifier(tok):
                raise SyntaxError(f"'{tok}' is not a valid parameter name")
            if tok in params:
                raise SyntaxError(f"Duplicate parameter '{tok}'")
            params.append(tok)
            tok = next_token(src)
            if tok == ":":
                break
            if tok != ",":
                raise SyntaxError(f"Expected ',' or ':' but found '{tok}'")
            tok = next_token(src)
    body = _parse_expr(src)
    return LambdaExpr(params, body)


def _parse_operands(src):
    """Parse call arguments after the opening '(' has been consumed."""
    operands = []
    if src.current() == ")":
        src.pop()
        return operands
    while True:
        operands.append(_parse_expr(src))
        tok = next_token(src)
        if tok == ")":
            return operands
        if tok != ",":
            raise SyntaxError(f"Expected ',' or ')' but found '{tok}'")


def read(s: str):
    """Tokenize the string and parse one expression from it."""
    buf = Buffer(tokenize(s))
    return _parse_expr(buf)


def read_strict(s: str):
    """Like read(), but raise SyntaxError if tokens remain after the expression."""
    buf = Buffer(tokenize(s))
    expr = _parse_expr(buf)
    if not buf.is_empty():
        raise SyntaxError(f"Unexpected token '{buf.current()}'")
    return expr
