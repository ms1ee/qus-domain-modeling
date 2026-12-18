"""Lexical analysis (tokenize) and syntactic analysis (parse) for PyCombinator."""

import re
import string

from src.buffer import Buffer
from src.expr import CallExpr, LambdaExpr, Literal, Name

_PUNCTUATION = ("(", ")", ",", ":")
_KEYWORDS = ("lambda",)
_RESERVED = set(_PUNCTUATION) | set(_KEYWORDS)

_DIGITS = "0123456789"
_IDENT_START = string.ascii_letters + "_"
_IDENT_CHARS = string.ascii_letters + string.digits + "_"

# A numeral may start with an optional sign, followed by a digit or ".digit".
_NUMERAL_START = re.compile(r"[+-]?(?:[0-9]|\.[0-9])")
# Longest valid numeral prefix: optional sign, mantissa, optional exponent.
_NUMERAL_RE = re.compile(r"[+-]?(?:[0-9]+\.?[0-9]*|\.[0-9]+)(?:[eE][+-]?[0-9]+)?")
_INT_PATTERN = re.compile(r"[+-]?[0-9]+")


def _parse_numeral(text):
    """Convert a numeral text into a Python int or float."""
    if _INT_PATTERN.fullmatch(text):
        return int(text)
    if _NUMERAL_RE.fullmatch(text):
        return float(text)
    raise SyntaxError(f"'{text}' is not a numeral")


def tokenize(s):
    """Split the source string into tokens.

    Numeral tokens are returned as Python numbers, every other token as str.
    """
    tokens = []
    i = 0
    n = len(s)
    while i < n:
        c = s[i]
        if c.isspace():
            i += 1
            continue
        if c in _PUNCTUATION:
            tokens.append(c)
            i += 1
            continue
        if _NUMERAL_START.match(s, i):
            m = _NUMERAL_RE.match(s, i)
            j = m.end()
            k = j
            while k < n and (s[k] in _IDENT_CHARS or s[k] == "."):
                k += 1
            text = s[i:k]
            if k > j:
                raise SyntaxError(f"'{text}' is not a numeral")
            tokens.append(_parse_numeral(text))
            i = j
            continue
        if c in _IDENT_START:
            j = i
            while j < n and s[j] in _IDENT_CHARS:
                j += 1
            tokens.append(s[i:j])
            i = j
            continue
        raise SyntaxError(f"'{c}' is not a token")
    return tokens


def next_token(src: Buffer):
    """Consume and return the next token from the buffer."""
    if not src.has_more():
        raise SyntaxError("Incomplete expression")
    return src.pop()


def _expect(src: Buffer, expected):
    """Consume the next token, which must equal `expected`."""
    if not src.has_more():
        raise SyntaxError("Incomplete expression")
    token = src.pop()
    if token != expected:
        raise SyntaxError(f"Unexpected token '{token}', expected '{expected}'")


def _is_number(token):
    return isinstance(token, (int, float)) and not isinstance(token, bool)


def _is_name(token):
    return isinstance(token, str) and token not in _RESERVED


def _read_lambda(src: Buffer):
    """Parse the remainder of a lambda expression after the 'lambda' keyword."""
    parameters = []
    if src.has_more() and src.current() != ":":
        while True:
            param = next_token(src)
            if not _is_name(param):
                raise SyntaxError(f"Unexpected token '{param}' in parameter list")
            if param in parameters:
                raise SyntaxError(f"Duplicate parameter '{param}'")
            parameters.append(param)
            if src.has_more() and src.current() == ",":
                src.pop()
                continue
            break
    _expect(src, ":")
    body = read_expr(src)
    return LambdaExpr(parameters, body)


def _read_calls(src: Buffer, head):
    """Parse any number of call suffixes following a primary expression."""
    while src.has_more() and src.current() == "(":
        src.pop()
        operands = []
        if src.has_more() and src.current() == ")":
            src.pop()
        else:
            while True:
                operands.append(read_expr(src))
                if src.has_more() and src.current() == ",":
                    src.pop()
                    continue
                _expect(src, ")")
                break
        head = CallExpr(head, operands)
    return head


def read_expr(src: Buffer):
    """Parse one expression from the buffer, consuming its tokens."""
    token = next_token(src)
    if isinstance(token, str) and token == "lambda":
        return _read_lambda(src)
    if _is_number(token):
        head = Literal(token)
    elif isinstance(token, str) and token == "(":
        head = read_expr(src)
        _expect(src, ")")
    elif _is_name(token):
        head = Name(token)
    else:
        raise SyntaxError(f"Unexpected token '{token}'")
    return _read_calls(src, head)


def read(s: str):
    """Tokenize the string and parse exactly one expression from it."""
    src = Buffer(tokenize(s))
    expr = read_expr(src)
    if src.has_more():
        raise SyntaxError(f"Unexpected token '{src.current()}'")
    return expr
