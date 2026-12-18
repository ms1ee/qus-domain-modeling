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


def _lex_token(text, i, prev):
    """Lex one token starting at index i (not whitespace). Returns (token, end_index)."""
    n = len(text)
    c = text[i]

    prev_ok = prev is None or (
        isinstance(prev, str)
        and (prev in ("(", ",", ":") or prev in SYMBOL_OPERATORS)
    )
    signed = (
        c in "+-"
        and prev_ok
        and i + 1 < n
        and (text[i + 1] in DIGITS or (text[i + 1] == "." and i + 2 < n and text[i + 2] in DIGITS))
    )
    if signed or c in DIGITS or (c == "." and i + 1 < n and text[i + 1] in DIGITS):
        j = i + 1 if signed else i
        while j < n:
            d = text[j]
            if d.isalnum() or d == "." or d == "_":
                j += 1
            elif d in "+-" and j > i and text[j - 1] in "eE":
                j += 1
            else:
                break
        lexeme = text[i:j]
        body = lexeme[1:] if signed else lexeme
        if not _NUMERAL_RE.fullmatch(body):
            raise SyntaxError(f"'{lexeme}' is not a numeral")
        value = _to_number(body)
        if signed and c == "-":
            value = -value
        return value, j

    if _is_ident_start(c):
        j = i
        while j < n and _is_ident_char(text[j]):
            j += 1
        return text[i:j], j

    if c in DELIMITERS:
        return c, i + 1

    if text[i:i + 2] in _TWO_CHAR_SYMBOLS:
        return text[i:i + 2], i + 2
    if c in _SYMBOL_CHARS:
        return c, i + 1

    raise SyntaxError(f"'{c}' is not a token")


def next_token(src: Buffer):
    """Read the next token from the buffer and advance; return None at end of input."""
    text = src.text
    n = len(text)
    i = src.position
    while i < n and text[i] in WHITESPACE:
        i += 1
    if i >= n:
        src.position = i
        return None
    token, end = _lex_token(text, i, src.previous)
    src.position = end
    src.previous = token
    return token


def tokenize(s):
    """Split source text into tokens.

    Numeral tokens are returned as Python numbers (int or float);
    every other token is returned as a str.
    """
    src = Buffer(s)
    tokens = []
    while True:
        token = next_token(src)
        if token is None:
            break
        tokens.append(token)
    return tokens


class _TokenStream:
    """Cursor over an already-lexed token list, used by the parser."""

    def __init__(self, tokens):
        self.tokens = list(tokens)
        self.index = 0

    def current(self):
        if self.index < len(self.tokens):
            return self.tokens[self.index]
        return None

    def pop(self):
        token = self.current()
        if self.index < len(self.tokens):
            self.index += 1
        return token

    def has_more(self):
        return self.index < len(self.tokens)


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
    src = _TokenStream(tokenize(s))
    if not src.has_more():
        raise SyntaxError("Incomplete expression")
    expr = _parse_expr(src)
    if src.has_more():
        raise SyntaxError(f"Unexpected token '{src.current()}' after expression")
    return expr
