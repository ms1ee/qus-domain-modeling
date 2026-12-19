"""Lexical analysis (tokenize) and syntax analysis (parse) for PyCombinator."""

import re

from src.buffer import Buffer
from src.expr import Literal, Name, CallExpr, LambdaExpr

DIGITS = "0123456789"
DELIMITERS = ("(", ")", ",", ":")
KEYWORDS = ("lambda",)
NUMERAL_PATTERN = re.compile(
    r"[+-]?(?:[0-9]+\.?[0-9]*|\.[0-9]+)(?:[eE][+-]?[0-9]+)?"
)


def _is_word_char(ch):
    return ch.isalnum() or ch in "._"


def _parse_numeral(text):
    """Convert numeral text to a Python int or float, or raise SyntaxError."""
    if not NUMERAL_PATTERN.fullmatch(text):
        raise SyntaxError(f"'{text}' is not a numeral")
    if any(ch in text for ch in ".eE"):
        return float(text)
    return int(text)


def _is_numeral_start(s, i):
    n = len(s)
    c = s[i]
    if c in DIGITS:
        return True
    if c == ".":
        return i + 1 < n and s[i + 1] in DIGITS
    if c in "+-":
        if i + 1 < n and s[i + 1] in DIGITS:
            return True
        return i + 2 < n and s[i + 1] == "." and s[i + 2] in DIGITS
    return False


def _scan_numeral(s, i):
    """Return the end index of the numeral candidate starting at i."""
    n = len(s)
    j = i
    if s[j] in "+-":
        j += 1
    while j < n:
        ch = s[j]
        if _is_word_char(ch):
            j += 1
        elif ch in "+-" and j > i and s[j - 1] in "eE":
            j += 1
        else:
            break
    return j


def tokenize(s):
    """Split the string into tokens.

    Numerals become Python numbers; every other token becomes a str.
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
        if _is_numeral_start(s, i):
            j = _scan_numeral(s, i)
            tokens.append(_parse_numeral(s[i:j]))
            i = j
            continue
        if c.isalpha() or c == "_":
            j = i
            while j < n and (s[j].isalnum() or s[j] == "_"):
                j += 1
            tokens.append(s[i:j])
            i = j
            continue
        raise SyntaxError(f"'{c}' is not a token")
    return tokens


def _is_numeral(token):
    return isinstance(token, (int, float)) and not isinstance(token, bool)


def _is_name(token):
    return (
        isinstance(token, str)
        and token not in DELIMITERS
        and token not in KEYWORDS
    )


def next_token(src: Buffer):
    """Consume and return the next token; raise if the input has ended."""
    token = src.pop()
    if token is None:
        raise SyntaxError("Incomplete expression")
    return token


def _read_primary(src: Buffer):
    token = next_token(src)
    if _is_numeral(token):
        return Literal(token)
    if token == "(":
        expr = read_expr(src)
        closing = next_token(src)
        if closing != ")":
            raise SyntaxError(f"Expected ')' but got '{closing}'")
        return expr
    if token in DELIMITERS:
        raise SyntaxError(f"Unexpected '{token}'")
    if token in KEYWORDS:
        raise SyntaxError(f"Unexpected keyword '{token}'")
    return Name(token)


def _read_call(src: Buffer):
    expr = _read_primary(src)
    while src.current() == "(":
        next_token(src)  # consume '('
        operands = []
        if src.current() == ")":
            next_token(src)
        else:
            while True:
                operands.append(read_expr(src))
                token = next_token(src)
                if token == ")":
                    break
                if token != ",":
                    raise SyntaxError(f"Expected ',' or ')' but got '{token}'")
        expr = CallExpr(expr, operands)
    return expr


def _read_lambda(src: Buffer):
    next_token(src)  # consume 'lambda'
    parameters = []
    if src.current() != ":":
        while True:
            token = next_token(src)
            if not _is_name(token):
                raise SyntaxError(f"'{token}' is not a parameter name")
            parameters.append(token)
            if src.current() == ",":
                next_token(src)
                continue
            break
    colon = next_token(src)
    if colon != ":":
        raise SyntaxError(f"Expected ':' but got '{colon}'")
    body = read_expr(src)
    return LambdaExpr(parameters, body)


def read_expr(src: Buffer):
    """Parse one expression from the buffer, consuming its tokens."""
    token = src.current()
    if token is None:
        raise SyntaxError("Incomplete expression")
    if token == "lambda":
        return _read_lambda(src)
    return _read_call(src)


def read(s: str):
    """Tokenize the string and parse exactly one expression from it."""
    src = Buffer(tokenize(s))
    expr = read_expr(src)
    if src.has_more():
        extra = src.current()
        raise SyntaxError(f"Unexpected token '{extra}' after expression")
    return expr
