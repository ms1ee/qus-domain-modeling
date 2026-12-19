"""Lexical analysis (tokenize) and syntactic analysis (parsing) of PyCombinator code."""

import re

from src.buffer import Buffer
from src.expr import Literal, Name, CallExpr, LambdaExpr

KEYWORDS = {"lambda"}
DELIMITERS = "(),:"
OPERATOR_CHARS = {"+", "-", "*", "/", "%"}
OPERATOR_TOKENS = {"+", "-", "*", "/", "%", "**", "//"}

_ADDITIVE_OPS = ("+", "-")
_TERM_OPS = ("*", "/", "//", "%")

_NUMERAL_RE = re.compile(
    r"[+-]?(?:"
    r"0[xX][0-9a-fA-F_]+"
    r"|0[oO][0-7_]+"
    r"|0[bB][01_]+"
    r"|(?:[0-9][0-9_]*\.?[0-9_]*|\.[0-9][0-9_]*)(?:[eE][+-]?[0-9]+)?"
    r")"
)
_IDENT_START = re.compile(r"[A-Za-z_]")
_IDENT_PART = re.compile(r"[A-Za-z0-9_]")


def _to_number(text):
    body = text.lstrip("+-")
    try:
        if body[:2].lower() in ("0x", "0o", "0b"):
            return int(text, 0)
        if "." in body or "e" in body or "E" in body:
            return float(text)
        return int(text)
    except ValueError:
        raise SyntaxError(f"'{text}' is not a numeral")


def _is_digit(ch):
    return "0" <= ch <= "9"


def _starts_numeral(s, i):
    n = len(s)
    if i >= n:
        return False
    if _is_digit(s[i]):
        return True
    return s[i] == "." and i + 1 < n and _is_digit(s[i + 1])


def _allows_sign(tokens):
    """A sign is part of a numeral only where an operand may begin."""
    if not tokens:
        return True
    prev = tokens[-1]
    return isinstance(prev, str) and prev in DELIMITERS


def tokenize(s):
    """Split a string into tokens.

    Numerals become Python numbers; every other token is a str.
    """
    tokens = []
    i = 0
    n = len(s)
    while i < n:
        c = s[i]
        if c.isspace():
            i += 1
            continue
        if c in DELIMITERS:
            tokens.append(c)
            i += 1
            continue
        signed = (
            c in "+-"
            and i + 1 < n
            and _starts_numeral(s, i + 1)
            and _allows_sign(tokens)
        )
        if signed or _starts_numeral(s, i):
            start = i
            j = i + 1 if signed else i
            while j < n:
                ch = s[j]
                if ch.isalnum() or ch in "._":
                    j += 1
                elif ch in "+-" and j > start and s[j - 1] in "eE" and not s[start:j].lower().startswith(("0x")):
                    j += 1
                else:
                    break
            text = s[start:j]
            if not _NUMERAL_RE.fullmatch(text):
                raise SyntaxError(f"'{text}' is not a numeral")
            tokens.append(_to_number(text))
            i = j
        elif c in "*/" and i + 1 < n and s[i + 1] == c:
            tokens.append(c + c)
            i += 2
        elif c in OPERATOR_CHARS:
            tokens.append(c)
            i += 1
        elif _IDENT_START.match(c):
            j = i + 1
            while j < n and _IDENT_PART.match(s[j]):
                j += 1
            tokens.append(s[i:j])
            i = j
        else:
            raise SyntaxError(f"'{c}' is not a token")
    return tokens


def next_token(src: Buffer):
    """Consume and return the next token of the buffer."""
    tok = src.pop()
    if tok is None:
        raise SyntaxError("Incomplete expression")
    return tok


def _is_number(tok):
    return isinstance(tok, (int, float)) and not isinstance(tok, bool)


def _is_identifier(tok):
    return isinstance(tok, str) and tok.isidentifier() and tok not in KEYWORDS


def _next_is_open_paren(src: Buffer):
    idx = src.index + 1
    return idx < len(src.tokens) and src.tokens[idx] == "("


def _parse_expression(src: Buffer):
    """Lowest precedence: additive infix operators."""
    left = _parse_term(src)
    while src.current() in _ADDITIVE_OPS:
        op = next_token(src)
        right = _parse_term(src)
        left = CallExpr(Name(op), [left, right])
    return left


def _parse_term(src: Buffer):
    left = _parse_unary(src)
    while src.current() in _TERM_OPS:
        op = next_token(src)
        right = _parse_unary(src)
        left = CallExpr(Name(op), [left, right])
    return left


def _parse_unary(src: Buffer):
    tok = src.current()
    if tok in ("+", "-") and not _next_is_open_paren(src):
        next_token(src)
        operand = _parse_unary(src)
        return CallExpr(Name(tok), [operand])
    return _parse_power(src)


def _parse_power(src: Buffer):
    base = _parse_postfix(src)
    if src.current() == "**":
        next_token(src)
        exponent = _parse_unary(src)
        return CallExpr(Name("**"), [base, exponent])
    return base


def _parse_postfix(src: Buffer):
    expr = _parse_primary(src)
    while src.current() == "(":
        next_token(src)
        operands = _parse_operands(src)
        expr = CallExpr(expr, operands)
    return expr


def _parse_operands(src: Buffer):
    operands = []
    if src.current() == ")":
        next_token(src)
        return operands
    while True:
        operands.append(_parse_expression(src))
        tok = next_token(src)
        if tok == ")":
            return operands
        if tok != ",":
            raise SyntaxError(f"Expected ',' or ')' but got '{tok}'")


def _parse_primary(src: Buffer):
    tok = next_token(src)
    if _is_number(tok):
        return Literal(tok)
    if tok == "(":
        expr = _parse_expression(src)
        closing = next_token(src)
        if closing != ")":
            raise SyntaxError(f"Expected ')' but got '{closing}'")
        return expr
    if tok == "lambda":
        return _parse_lambda(src)
    if _is_identifier(tok):
        return Name(tok)
    if isinstance(tok, str) and tok in OPERATOR_TOKENS and src.current() == "(":
        # Prefix call form of an operator, e.g. +(1, 2)
        return Name(tok)
    raise SyntaxError(f"Unexpected token '{tok}'")


def _parse_lambda(src: Buffer):
    params = []
    tok = next_token(src)
    if tok != ":":
        while True:
            if not _is_identifier(tok):
                raise SyntaxError(f"Expected parameter name but got '{tok}'")
            if tok in params:
                raise SyntaxError(f"Duplicate parameter '{tok}'")
            params.append(tok)
            tok = next_token(src)
            if tok == ":":
                break
            if tok != ",":
                raise SyntaxError(f"Expected ',' or ':' but got '{tok}'")
            tok = next_token(src)
    body = _parse_expression(src)
    return LambdaExpr(params, body)


def read(s: str):
    """Tokenize the string and parse exactly one expression from it."""
    src = Buffer(tokenize(s))
    expr = _parse_expression(src)
    if src.has_more():
        raise SyntaxError(f"Unexpected token '{src.current()}'")
    return expr
