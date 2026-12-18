"""Lexical analysis and syntax analysis for PyCombinator.

Grammar (informal):
    expr      := primary ( '(' [expr (',' expr)*] ')' )*
    primary   := NUMBER | NAME | '(' expr ')' | lambda_expr
    lambda    := 'lambda' [NAME (',' NAME)*] ':' expr
"""

import re
import string

from src.buffer import Buffer
from src.expr import CallExpr, Literal, Name, LambdaExpr

DIGITS = "0123456789"
LETTERS = string.ascii_letters
DELIMITERS = ("(", ")", ",", ":")
KEYWORDS = ("lambda",)

_NUMERAL_RE = re.compile(r"(?:[0-9]+\.?[0-9]*|\.[0-9]+)(?:[eE][+-]?[0-9]+)?")
_DECIMAL_PREFIX_RE = re.compile(r"[0-9]+\.?[0-9]*|\.[0-9]+")


def _is_ident_start(c):
    return c == "_" or c in LETTERS


def _is_ident_char(c):
    return c == "_" or c in LETTERS or c in DIGITS


def _scan_numeral(s, start):
    """Return the end index of the numeral-like run starting at start."""
    j = start
    n = len(s)
    while j < n:
        c = s[j]
        if _is_ident_char(c) or c == ".":
            j += 1
        elif c in "+-" and j > start and s[j - 1] in "eE" \
                and _DECIMAL_PREFIX_RE.fullmatch(s[start:j - 1]):
            # exponent sign, e.g. 1e-5
            j += 1
        else:
            break
    return j


def _parse_numeral(text):
    """Convert numeral text to a Python int or float."""
    if not _NUMERAL_RE.fullmatch(text):
        raise SyntaxError(f"'{text}' is not a numeral")
    if any(ch in text for ch in ".eE"):
        return float(text)
    return int(text)


def tokenize(s):
    """Split the string s into tokens.

    Numeral tokens are returned as Python numbers; every other token is a str.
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
        elif c in DIGITS or (c == "." and i + 1 < n and s[i + 1] in DIGITS):
            j = _scan_numeral(s, i)
            tokens.append(_parse_numeral(s[i:j]))
            i = j
        elif _is_ident_start(c):
            j = i + 1
            while j < n and _is_ident_char(s[j]):
                j += 1
            tokens.append(s[i:j])
            i = j
        else:
            raise SyntaxError(f"'{c}' is not a token")
    return tokens


def next_token(src: Buffer):
    """Consume and return the next token of the buffer.

    Raises SyntaxError("Incomplete expression") if the buffer is exhausted.
    """
    if not src.has_more():
        raise SyntaxError("Incomplete expression")
    return src.pop()


def _is_name(token):
    return (isinstance(token, str)
            and token not in DELIMITERS
            and token not in KEYWORDS
            and _is_ident_start(token[0]))


def _read_operands(src):
    """Read call operands after the opening parenthesis has been consumed."""
    operands = []
    if src.has_more() and src.current() == ")":
        next_token(src)
        return operands
    while True:
        operands.append(_read_expr(src))
        token = next_token(src)
        if token == ")":
            return operands
        if token != ",":
            raise SyntaxError(f"Expected ',' or ')' but got '{token}'")


def _read_lambda(src):
    """Read a lambda expression after the 'lambda' keyword has been consumed."""
    params = []
    if src.has_more() and src.current() == ":":
        next_token(src)
    else:
        while True:
            token = next_token(src)
            if not _is_name(token):
                raise SyntaxError(f"Expected parameter name but got '{token}'")
            if token in params:
                raise SyntaxError(f"Duplicate parameter '{token}'")
            params.append(token)
            token = next_token(src)
            if token == ":":
                break
            if token != ",":
                raise SyntaxError(
                    f"Expected ',' or ':' in lambda parameters but got '{token}'")
    body = _read_expr(src)
    return LambdaExpr(params, body)


def _read_expr(src):
    """Parse one expression from the buffer."""
    token = next_token(src)
    if isinstance(token, (int, float)):
        expr = Literal(token)
    elif token == "lambda":
        expr = _read_lambda(src)
    elif token == "(":
        expr = _read_expr(src)
        closing = next_token(src)
        if closing != ")":
            raise SyntaxError(f"Expected ')' but got '{closing}'")
    elif _is_name(token):
        expr = Name(token)
    else:
        raise SyntaxError(f"Unexpected token '{token}'")

    # Postfix call expressions, including immediately invoked lambdas.
    while src.has_more() and src.current() == "(":
        next_token(src)
        expr = CallExpr(expr, _read_operands(src))
    return expr


def read(s: str):
    """Tokenize the string s and parse exactly one expression from it."""
    src = Buffer(tokenize(s))
    if not src.has_more():
        raise SyntaxError("Incomplete expression")
    expr = _read_expr(src)
    if src.has_more():
        raise SyntaxError(f"Unexpected token '{src.current()}'")
    return expr
