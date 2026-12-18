"""Lexical analysis and syntactic analysis for PyCombinator."""

import re

from src.buffer import Buffer
from src.expr import Literal, Name, CallExpr, LambdaExpr

DELIMITERS = ("(", ")", ",", ":")
LAMBDA_KEYWORDS = ("lambda", "fn")
KEYWORDS = LAMBDA_KEYWORDS

_DIGITS = "0123456789"
_INT_PATTERN = re.compile(r"-?[0-9]+")
_FLOAT_PATTERN = re.compile(r"-?(?:[0-9]+\.[0-9]*|\.[0-9]+)")


def _is_name_start(c):
    return c.isascii() and (c.isalpha() or c == "_")


def _is_name_char(c):
    return c.isascii() and (c.isalnum() or c == "_")


def _is_numeral_char(c):
    return c.isascii() and (c.isalnum() or c in "._")


def _is_numeral_start(s, i):
    c = s[i]
    n = len(s)
    if c in _DIGITS:
        return True
    if c == "-" and i + 1 < n and (s[i + 1] in _DIGITS or s[i + 1] == "."):
        return True
    if c == "." and i + 1 < n and s[i + 1] in _DIGITS:
        return True
    return False


def _parse_numeral(text):
    if _INT_PATTERN.fullmatch(text):
        return int(text)
    if _FLOAT_PATTERN.fullmatch(text):
        return float(text)
    raise SyntaxError(f"'{text}' is not a numeral")


def tokenize(s):
    """Convert a string into a list of tokens.

    Numeral tokens are Python numbers (int or float); every other token is a str.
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
        if _is_name_start(c):
            j = i + 1
            while j < n and _is_name_char(s[j]):
                j += 1
            tokens.append(s[i:j])
            i = j
            continue
        if _is_numeral_start(s, i):
            j = i + 1
            while j < n and _is_numeral_char(s[j]):
                j += 1
            tokens.append(_parse_numeral(s[i:j]))
            i = j
            continue
        raise SyntaxError(f"'{c}' is not a token")
    return tokens


def next_token(src: Buffer):
    """Consume and return the next token from the buffer.

    Raises SyntaxError("Incomplete expression") if the input has ended.
    """
    if src.current() is None:
        raise SyntaxError("Incomplete expression")
    return src.pop()


def _is_parameter(tok):
    return (
        isinstance(tok, str)
        and tok.isidentifier()
        and tok not in KEYWORDS
        and tok not in DELIMITERS
    )


def _read_lambda(src):
    """Parse the part of a lambda expression after its keyword."""
    params = []
    if src.current() == ":":
        next_token(src)
    else:
        while True:
            tok = next_token(src)
            if not _is_parameter(tok):
                raise SyntaxError(f"'{tok}' is not a parameter name")
            if tok in params:
                raise SyntaxError(f"Duplicate parameter '{tok}'")
            params.append(tok)
            sep = next_token(src)
            if sep == ":":
                break
            if sep != ",":
                raise SyntaxError(f"Expected ',' or ':' but got '{sep}'")
    body = _read_expr(src)
    return LambdaExpr(params, body)


def _read_compound(src):
    """Parse an expression whose opening parenthesis has been consumed."""
    head = src.current()
    if head is None:
        raise SyntaxError("Incomplete expression")
    if head in LAMBDA_KEYWORDS:
        next_token(src)
        expr = _read_lambda(src)
    else:
        operator = _read_expr(src)
        operands = []
        while True:
            cur = src.current()
            if cur is None:
                raise SyntaxError("Incomplete expression")
            if cur == ")":
                break
            operands.append(_read_expr(src))
        expr = CallExpr(operator, operands)
    closing = next_token(src)
    if closing != ")":
        raise SyntaxError(f"Expected ')' but got '{closing}'")
    return expr


def _read_expr(src):
    token = next_token(src)
    if isinstance(token, (int, float)):
        return Literal(token)
    if token == "(":
        return _read_compound(src)
    if token in LAMBDA_KEYWORDS:
        return _read_lambda(src)
    if token in (")", ",", ":"):
        raise SyntaxError(f"Unexpected '{token}'")
    return Name(token)


def read(s: str):
    """Tokenize the string and parse one expression from it."""
    src = Buffer(tokenize(s))
    return _read_expr(src)
