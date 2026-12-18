"""Lexical analysis (tokenize) and syntax analysis (parse) for PyCombinator."""

import re
import string

from src.buffer import Buffer
from src.expr import Literal, Name, CallExpr, LambdaExpr

_NUMERAL_PATTERN = r"-?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?"
_NUMERAL_RE = re.compile(_NUMERAL_PATTERN)
_NUMERAL_SCAN = re.compile(_NUMERAL_PATTERN)
_DELIMITERS = "(),:"
_WHITESPACE = " \t\r\n\f\v"
_KEYWORDS = {"lambda"}
_IDENT_START = set(string.ascii_letters + "_")
_IDENT_BODY = _IDENT_START | set(string.digits)
_NUMERAL_START = set(string.digits + ".")
_NUMERAL_BODY = set(string.ascii_letters + string.digits + "._")


def _make_numeral(text):
    """Convert a numeral text to a Python int or float, or raise SyntaxError."""
    if not _NUMERAL_RE.fullmatch(text):
        raise SyntaxError(f"'{text}' is not a numeral")
    if any(ch in text for ch in ".eE"):
        return float(text)
    return int(text)


def tokenize(s):
    """Split a source string into tokens.

    Numeral tokens are returned as Python numbers; every other token is a str.
    """
    tokens = []
    i = 0
    n = len(s)
    while i < n:
        c = s[i]
        if c in _WHITESPACE:
            i += 1
        elif c in _DELIMITERS:
            tokens.append(c)
            i += 1
        elif c in _NUMERAL_START or (
            c == "-" and i + 1 < n and (s[i + 1] in _NUMERAL_START)
        ):
            m = _NUMERAL_SCAN.match(s, i)
            j = m.end() if m else i + 1
            while j < n and s[j] in _NUMERAL_BODY:
                j += 1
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


def next_token(src):
    """Consume and return the next token of the buffer.

    Raises SyntaxError("Incomplete expression") if the input is exhausted.
    """
    if not src.has_more():
        raise SyntaxError("Incomplete expression")
    return src.pop()


def _is_number(token):
    return isinstance(token, (int, float))


def _is_name(token):
    return (
        isinstance(token, str)
        and token not in _KEYWORDS
        and token.isidentifier()
    )


def _expect(src, expected):
    token = next_token(src)
    if token != expected:
        raise SyntaxError(f"Expected '{expected}' but got '{token}'")


def _parse_operands(src):
    """Parse call arguments after an opening parenthesis has been consumed."""
    operands = []
    if src.has_more() and src.current() == ")":
        src.pop()
        return operands
    while True:
        operands.append(_parse_expr(src))
        token = next_token(src)
        if token == ")":
            return operands
        if token != ",":
            raise SyntaxError(f"Expected ',' or ')' but got '{token}'")


def _parse_lambda(src):
    """Parse a lambda expression after the 'lambda' keyword has been consumed."""
    parameters = []
    if src.has_more() and src.current() == ":":
        src.pop()
    else:
        while True:
            token = next_token(src)
            if not _is_name(token):
                raise SyntaxError(f"'{token}' is not a valid parameter name")
            if token in parameters:
                raise SyntaxError(f"Duplicate parameter '{token}'")
            parameters.append(token)
            token = next_token(src)
            if token == ":":
                break
            if token != ",":
                raise SyntaxError(
                    f"Expected ',' or ':' in lambda parameters but got '{token}'"
                )
    body = _parse_expr(src)
    return LambdaExpr(parameters, body)


def _parse_expr(src):
    """Parse one expression from the buffer."""
    token = next_token(src)
    if _is_number(token):
        expr = Literal(token)
    elif token == "lambda":
        return _parse_lambda(src)
    elif token == "(":
        expr = _parse_expr(src)
        _expect(src, ")")
    elif _is_name(token):
        expr = Name(token)
    else:
        raise SyntaxError(f"'{token}' cannot start an expression")

    # Postfix call expressions: primary '(' [args] ')' ...
    while src.has_more() and src.current() == "(":
        src.pop()
        operands = _parse_operands(src)
        expr = CallExpr(expr, operands)
    return expr


def read(s):
    """Tokenize the string and parse exactly one expression from it."""
    src = Buffer(tokenize(s))
    expr = _parse_expr(src)
    if src.has_more():
        raise SyntaxError(f"Unexpected token '{src.current()}'")
    return expr
