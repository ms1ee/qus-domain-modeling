"""Lexical analysis and syntax analysis for PyCombinator source text."""

import re

from .buffer import Buffer
from .expr import Literal, Name, CallExpr, LambdaExpr

KEYWORDS = frozenset({"lambda"})
DELIMITERS = "(),:"
WHITESPACE = " \t\r\n\f\v"
DIGITS = "0123456789"
SYMBOL_OPERATORS = frozenset({"+", "-", "*", "/", "//", "%", "**"})
_SYMBOL_CHARS = "+-*/%"
_TWO_CHAR_SYMBOLS = ("//", "**")

# Binary operator precedence (higher binds tighter).
_BINARY_PRECEDENCE = {"+": 1, "-": 1, "*": 2, "/": 2, "//": 2, "%": 2, "**": 3}
_UNARY_OPERAND_PRECEDENCE = 3

_NUMERAL_RE = re.compile(r"(?:\d+\.?\d*|\.\d+)(?:[eE][+-]?\d+)?")
_INT_RE = re.compile(r"\d+")
_IDENT_RE = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")


def _is_ident_start(c):
    return c == "_" or ("a" <= c <= "z") or ("A" <= c <= "Z")


def _is_ident_char(c):
    return _is_ident_start(c) or c in DIGITS


def _to_number(body):
    if _INT_RE.fullmatch(body):
        return int(body)
    return float(body)


def tokenize(s):
    """Split source text into tokens.

    Numeral tokens are returned as Python numbers (int or float);
    every other token is returned as a str.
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

        prev_ok = not tokens or (
            isinstance(tokens[-1], str)
            and (tokens[-1] in ("(", ",", ":") or tokens[-1] in SYMBOL_OPERATORS)
        )
        signed = (
            c in "+-"
            and prev_ok
            and i + 1 < n
            and (s[i + 1] in DIGITS or (s[i + 1] == "." and i + 2 < n and s[i + 2] in DIGITS))
        )
        if signed or c in DIGITS or (c == "." and i + 1 < n and s[i + 1] in DIGITS):
            j = i + 1 if signed else i
            while j < n:
                d = s[j]
                if d.isalnum() or d == "." or d == "_":
                    j += 1
                elif d in "+-" and j > i and s[j - 1] in "eE":
                    j += 1
                else:
                    break
            text = s[i:j]
            body = text[1:] if signed else text
            if not _NUMERAL_RE.fullmatch(body):
                raise SyntaxError(f"'{text}' is not a numeral")
            value = _to_number(body)
            if signed and c == "-":
                value = -value
            tokens.append(value)
            i = j
            continue

        if _is_ident_start(c):
            j = i
            while j < n and _is_ident_char(s[j]):
                j += 1
            tokens.append(s[i:j])
            i = j
            continue

        if s[i:i + 2] in _TWO_CHAR_SYMBOLS:
            tokens.append(s[i:i + 2])
            i += 2
            continue
        if c in _SYMBOL_CHARS:
            tokens.append(c)
            i += 1
            continue

        raise SyntaxError(f"'{c}' is not a token")
    return tokens


def next_token(src: Buffer):
    """Consume and return the next token from the buffer, or None if exhausted."""
    return src.pop()


def _is_identifier(tok):
    return (
        isinstance(tok, str)
        and tok not in KEYWORDS
        and _IDENT_RE.fullmatch(tok) is not None
    )


def _is_name(tok):
    return isinstance(tok, str) and (tok in SYMBOL_OPERATORS or _is_identifier(tok))


def _expect(src, expected):
    tok = src.current()
    if tok is None:
        raise SyntaxError("Incomplete expression")
    if isinstance(tok, str) and tok == expected:
        src.pop()
        return
    raise SyntaxError(f"Unexpected token '{tok}', expected '{expected}'")


def _parse_expr(src, min_prec=1):
    """Parse an expression using precedence climbing over binary operators."""
    left = _parse_unary(src)
    while True:
        tok = src.current()
        if not isinstance(tok, str) or tok not in _BINARY_PRECEDENCE:
            break
        prec = _BINARY_PRECEDENCE[tok]
        if prec < min_prec:
            break
        src.pop()
        next_min = prec if tok == "**" else prec + 1  # ** is right-associative
        right = _parse_expr(src, next_min)
        left = CallExpr(Name(tok), [left, right])
    return left


def _parse_unary(src):
    tok = src.current()
    if isinstance(tok, str) and tok in ("+", "-"):
        following = src.tokens[src.index + 1] if src.index + 1 < len(src.tokens) else None
        if following != "(":
            src.pop()
            operand = _parse_expr(src, _UNARY_OPERAND_PRECEDENCE)
            return CallExpr(Name(tok), [operand])
    return _parse_postfix(src)


def _parse_postfix(src):
    expr = _parse_atom(src)
    while src.has_more() and src.current() == "(":
        src.pop()
        operands = []
        if src.current() != ")":
            operands.append(_parse_expr(src))
            while src.current() == ",":
                src.pop()
                operands.append(_parse_expr(src))
        _expect(src, ")")
        expr = CallExpr(expr, operands)
    return expr


def _parse_atom(src):
    tok = src.current()
    if tok is None:
        raise SyntaxError("Incomplete expression")
    if not isinstance(tok, str):
        src.pop()
        return Literal(tok)
    if tok == "(":
        src.pop()
        expr = _parse_expr(src)
        _expect(src, ")")
        return expr
    if tok == "lambda":
        return _parse_lambda(src)
    if _is_name(tok):
        src.pop()
        return Name(tok)
    raise SyntaxError(f"Unexpected token '{tok}'")


def _parse_lambda(src):
    src.pop()  # consume 'lambda'
    params = []
    if src.current() != ":":
        while True:
            tok = src.current()
            if tok is None:
                raise SyntaxError("Incomplete expression")
            if not _is_identifier(tok):
                raise SyntaxError(f"'{tok}' is not a valid parameter name")
            if tok in params:
                raise SyntaxError(f"Duplicate parameter '{tok}'")
            params.append(tok)
            src.pop()
            if src.current() == ",":
                src.pop()
                continue
            break
    _expect(src, ":")
    body = _parse_expr(src)
    return LambdaExpr(params, body)


def read(s: str):
    """Tokenize the string and parse exactly one expression from it."""
    src = Buffer(tokenize(s))
    if not src.has_more():
        raise SyntaxError("Incomplete expression")
    expr = _parse_expr(src)
    if src.has_more():
        raise SyntaxError(f"Unexpected token '{src.current()}' after expression")
    return expr
