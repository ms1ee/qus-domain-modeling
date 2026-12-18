"""Lexical analysis (tokenize) and syntax analysis (parse) for PyCombinator."""

import re
import string

from src.buffer import Buffer
from src.expr import Literal, Name, CallExpr, LambdaExpr

_DELIMITERS = frozenset("(),:")
_OPERATORS = frozenset({"+", "-", "*", "/", "%", "**", "//"})
_KEYWORDS = frozenset({"lambda"})
_DIGITS = frozenset("0123456789")
_IDENT_START = frozenset(string.ascii_letters + "_")
_IDENT_BODY = _IDENT_START | _DIGITS
_DIGIT_GROUP = r"[0-9](?:_?[0-9])*"
_DECIMAL_RE = re.compile(
    rf"(?:{_DIGIT_GROUP}\.?(?:{_DIGIT_GROUP})?|\.{_DIGIT_GROUP})(?:[eE][+-]?{_DIGIT_GROUP})?"
)
_PREFIXES = ("0x", "0o", "0b")


# ---------------------------------------------------------------------------
# Lexer
# ---------------------------------------------------------------------------

def _scan_numeral(s, start):
    """Return the end index of a numeral-like run beginning at start."""
    n = len(s)
    prefixed = s[start:start + 2].lower() in _PREFIXES
    j = start
    while j < n:
        c = s[j]
        if c in _IDENT_BODY or c == ".":
            j += 1
        elif c in "+-" and not prefixed and j > start and s[j - 1] in "eE":
            j += 1
        else:
            break
    return j


def _make_numeral(text):
    """Convert numeral text (optionally signed) into a Python number."""
    sign = text[0] if text[:1] in ("+", "-") else ""
    body = text[len(sign):]
    if body[:2].lower() in _PREFIXES:
        try:
            value = int(body, 0)
        except ValueError:
            raise SyntaxError(f"'{text}' is not a numeral") from None
        return -value if sign == "-" else value
    if _DECIMAL_RE.fullmatch(body) is None:
        raise SyntaxError(f"'{text}' is not a numeral")
    clean = body.replace("_", "")
    if any(c in clean for c in ".eE"):
        return float(sign + clean)
    return int(sign + clean)


def _starts_signed_numeral(s, i):
    k = i + 1
    n = len(s)
    if k >= n:
        return False
    if s[k] in _DIGITS:
        return True
    return s[k] == "." and k + 1 < n and s[k + 1] in _DIGITS


def _sign_allowed(tokens):
    """A sign directly starts a numeral at the beginning or after '(', ',', ':' or an operator."""
    if not tokens:
        return True
    last = tokens[-1]
    if not isinstance(last, str):
        return False
    return last in ("(", ",", ":") or last in _OPERATORS


def tokenize(s: str) -> list:
    """Split source text into tokens.

    Numerals become Python numbers; every other token is a str.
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
        elif s.startswith("**", i):
            tokens.append("**")
            i += 2
        elif s.startswith("//", i):
            tokens.append("//")
            i += 2
        elif c in "+-":
            if _starts_signed_numeral(s, i) and _sign_allowed(tokens):
                j = _scan_numeral(s, i + 1)
                tokens.append(_make_numeral(s[i:j]))
                i = j
            else:
                tokens.append(c)
                i += 1
        elif c in "*/%":
            tokens.append(c)
            i += 1
        elif c in _DIGITS or (c == "." and i + 1 < n and s[i + 1] in _DIGITS):
            j = _scan_numeral(s, i)
            tokens.append(_make_numeral(s[i:j]))
            i = j
        elif c in _IDENT_START:
            j = i + 1
            while j < n and s[j] in _IDENT_BODY:
                j += 1
            tokens.append(s[i:j])
            i = j
        else:
            raise SyntaxError(f"'{c}' is not a token")
    return tokens


def next_token(src: Buffer):
    """Consume and return the next token from the buffer.

    Raises SyntaxError("Incomplete expression") if no tokens remain.
    """
    if not src.has_more():
        raise SyntaxError("Incomplete expression")
    return src.pop()


# ---------------------------------------------------------------------------
# Parser
# ---------------------------------------------------------------------------

def _is_number(tok):
    return isinstance(tok, (int, float)) and not isinstance(tok, bool)


def _is_name(tok):
    return (
        isinstance(tok, str)
        and tok not in _DELIMITERS
        and tok not in _OPERATORS
        and tok not in _KEYWORDS
    )


def _unexpected(tok):
    return SyntaxError(f"Unexpected token '{tok}'")


def _parse_expr(src: Buffer):
    """expr := term (('+' | '-') term)*"""
    left = _parse_term(src)
    while isinstance(src.current(), str) and src.current() in ("+", "-"):
        op = next_token(src)
        right = _parse_term(src)
        left = CallExpr(Name(op), [left, right])
    return left


def _parse_term(src: Buffer):
    """term := unary (('*' | '/' | '//' | '%') unary)*"""
    left = _parse_unary(src)
    while isinstance(src.current(), str) and src.current() in ("*", "/", "//", "%"):
        op = next_token(src)
        right = _parse_unary(src)
        left = CallExpr(Name(op), [left, right])
    return left


def _parse_unary(src: Buffer):
    """unary := ('-' | '+') unary | power"""
    if isinstance(src.current(), str) and src.current() in ("+", "-"):
        op = next_token(src)
        operand = _parse_unary(src)
        if op == "-":
            return CallExpr(Name("neg"), [operand])
        return operand
    return _parse_power(src)


def _parse_power(src: Buffer):
    """power := postfix ('**' unary)?"""
    base = _parse_postfix(src)
    if isinstance(src.current(), str) and src.current() == "**":
        next_token(src)
        exponent = _parse_unary(src)
        return CallExpr(Name("**"), [base, exponent])
    return base


def _parse_postfix(src: Buffer):
    """postfix := primary ('(' operands ')')*"""
    expr = _parse_primary(src)
    while src.current() == "(":
        next_token(src)
        operands = _parse_operands(src)
        expr = CallExpr(expr, operands)
    return expr


def _parse_primary(src: Buffer):
    """primary := number | name | lambda-expression | '(' expr ')'"""
    tok = next_token(src)
    if _is_number(tok):
        return Literal(tok)
    if isinstance(tok, str) and tok == "lambda":
        parameters = _parse_params(src)
        body = _parse_expr(src)
        return LambdaExpr(parameters, body)
    if tok == "(":
        expr = _parse_expr(src)
        closing = next_token(src)
        if closing != ")":
            raise _unexpected(closing)
        return expr
    if _is_name(tok):
        return Name(tok)
    raise _unexpected(tok)


def _parse_params(src: Buffer):
    """Parse 'parameter list :' after the lambda keyword."""
    parameters = []
    if src.current() == ":":
        next_token(src)
        return parameters
    while True:
        tok = next_token(src)
        if not _is_name(tok):
            raise _unexpected(tok)
        if tok in parameters:
            raise SyntaxError(f"Duplicate parameter '{tok}'")
        parameters.append(tok)
        tok = next_token(src)
        if tok == ":":
            return parameters
        if tok != ",":
            raise _unexpected(tok)


def _parse_operands(src: Buffer):
    """Parse call operands after '(' up to and including ')'."""
    operands = []
    if src.current() == ")":
        next_token(src)
        return operands
    while True:
        operands.append(_parse_expr(src))
        tok = next_token(src)
        if tok == ")":
            return operands
        if tok != ",":
            raise _unexpected(tok)


def read(s: str):
    """Tokenize the string and parse exactly one expression from it."""
    src = Buffer(tokenize(s))
    expr = _parse_expr(src)
    if src.has_more():
        raise _unexpected(src.current())
    return expr
