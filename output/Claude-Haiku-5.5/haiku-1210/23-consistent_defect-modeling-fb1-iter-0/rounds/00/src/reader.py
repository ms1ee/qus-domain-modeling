"""Lexical analysis and syntax analysis for PyCombinator."""

import re

from src.buffer import Buffer
from src.expr import Literal, Name, CallExpr, LambdaExpr

KEYWORDS = ("lambda",)
DELIMITERS = "(),:"
INCOMPLETE = "Incomplete expression"

_INT_RE = re.compile(r"-?[0-9]+")
_FLOAT_RE = re.compile(r"-?(?:[0-9]+\.[0-9]*|\.[0-9]+)")


def _is_digit(ch):
    return "0" <= ch <= "9"


def _starts_numeral(s, i):
    """Return True if position i begins a numeral."""
    c = s[i]
    n = len(s)
    if _is_digit(c):
        return True
    if c == "-" and i + 1 < n and (_is_digit(s[i + 1]) or s[i + 1] == "."):
        return True
    if c == "." and i + 1 < n and _is_digit(s[i + 1]):
        return True
    return False


def _parse_numeral(text):
    """Convert numeral text into a Python int or float."""
    if _INT_RE.fullmatch(text):
        return int(text)
    if _FLOAT_RE.fullmatch(text):
        return float(text)
    raise SyntaxError(f"'{text}' is not a numeral")


def tokenize(s):
    """Split source text into tokens.

    Numeral tokens become Python numbers; every other token is a str.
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
        if _starts_numeral(s, i):
            j = i + 1
            while j < n and (s[j].isalnum() or s[j] in "._"):
                j += 1
            tokens.append(_parse_numeral(s[i:j]))
            i = j
            continue
        if c.isalpha() or c == "_":
            j = i + 1
            while j < n and (s[j].isalnum() or s[j] == "_"):
                j += 1
            tokens.append(s[i:j])
            i = j
            continue
        raise SyntaxError(f"'{c}' is not a token")
    return tokens


def next_token(src):
    """Consume and return the next token from the buffer.

    Raises SyntaxError if the input has ended.
    """
    if not src.has_more():
        raise SyntaxError(INCOMPLETE)
    return src.pop()


def _is_number(token):
    return isinstance(token, (int, float)) and not isinstance(token, bool)


def _is_identifier(token):
    return (
        isinstance(token, str)
        and token.isidentifier()
        and token not in KEYWORDS
    )


def _parse_lambda(src):
    """Parse the remainder of a lambda expression after the 'lambda' keyword."""
    parameters = []
    token = next_token(src)
    if token != ":":
        while True:
            if not _is_identifier(token):
                raise SyntaxError(f"Invalid parameter '{token}'")
            parameters.append(token)
            separator = next_token(src)
            if separator == ":":
                break
            if separator != ",":
                raise SyntaxError(
                    f"Unexpected token '{separator}' in parameter list"
                )
            token = next_token(src)
    body = _parse_expression(src)
    return LambdaExpr(parameters, body)


def _parse_operands(src):
    """Parse call operands after an opening parenthesis has been consumed."""
    operands = []
    if src.current() == ")":
        src.pop()
        return operands
    while True:
        operands.append(_parse_expression(src))
        separator = next_token(src)
        if separator == ")":
            return operands
        if separator != ",":
            raise SyntaxError(f"Expected ',' or ')' but got '{separator}'")


def _parse_expression(src):
    """Parse one expression from the buffer."""
    token = next_token(src)
    if _is_number(token):
        expr = Literal(token)
    elif token == "lambda":
        expr = _parse_lambda(src)
    elif token == "(":
        expr = _parse_expression(src)
        closing = next_token(src)
        if closing != ")":
            raise SyntaxError(f"Expected ')' but got '{closing}'")
    elif _is_identifier(token):
        expr = Name(token)
    else:
        raise SyntaxError(f"Unexpected token '{token}'")

    while src.has_more() and src.current() == "(":
        src.pop()
        expr = CallExpr(expr, _parse_operands(src))
    return expr


def read(s):
    """Tokenize the string and parse one expression from it."""
    src = Buffer(tokenize(s))
    return _parse_expression(src)
