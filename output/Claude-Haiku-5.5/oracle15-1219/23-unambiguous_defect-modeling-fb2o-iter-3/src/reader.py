"""Lexical analysis and parsing for PyCombinator."""

import re

from src.buffer import Buffer
from src.expr import Literal, Name, CallExpr, LambdaExpr

DELIMITERS = ("(", ")", ",", ":")
KEYWORDS = ("lambda",)
OPERATOR_CHARS = "+-*/%"
TWO_CHAR_OPERATORS = ("//", "**")
LITERAL_PREFIX_TOKENS = ("(", ",", ":")

_DIGITS = r"\d+(?:_\d+)*"
_HEX = r"0[xX][0-9a-fA-F]+(?:_[0-9a-fA-F]+)*"
_OCT = r"0[oO][0-7]+(?:_[0-7]+)*"
_BIN = r"0[bB][01]+(?:_[01]+)*"
INTEGER_PATTERN = re.compile(_DIGITS)
PREFIXED_INT_PATTERN = re.compile(f"{_HEX}|{_OCT}|{_BIN}")
FLOAT_PATTERN = re.compile(
    rf"(?:{_DIGITS}\.?(?:{_DIGITS})?|\.{_DIGITS})(?:[eE][+-]?{_DIGITS})?"
)


def _is_digit(ch):
    return "0" <= ch <= "9"


def _scan_numeral(s, start):
    """Return the end index of a run of characters that may form a numeral."""
    j = start
    n = len(s)
    while j < n:
        ch = s[j]
        if ch.isalnum() or ch in "._":
            j += 1
        elif ch in "+-" and j > start and s[j - 1] in "eE":
            j += 1
        else:
            break
    return j


def _make_numeral(text):
    if PREFIXED_INT_PATTERN.fullmatch(text):
        clean = text.replace("_", "")
        base = {"x": 16, "o": 8, "b": 2}[clean[1].lower()]
        return int(clean[2:], base)
    if INTEGER_PATTERN.fullmatch(text):
        return int(text.replace("_", ""))
    if FLOAT_PATTERN.fullmatch(text):
        return float(text.replace("_", ""))
    raise SyntaxError(f"'{text}' is not a numeral")


def _signed_literal_allowed(tokens):
    """A sign directly before a number is part of the literal only at operand positions."""
    if not tokens:
        return True
    last = tokens[-1]
    return isinstance(last, str) and last in LITERAL_PREFIX_TOKENS


def tokenize(s):
    """Convert a string into a list of tokens.

    Numerals become Python numbers; every other token is a str.
    Whitespace is skipped.
    """
    tokens = []
    i = 0
    n = len(s)
    while i < n:
        c = s[i]
        if c.isspace():
            i += 1
        elif _is_digit(c) or (c == "." and i + 1 < n and _is_digit(s[i + 1])):
            j = _scan_numeral(s, i)
            tokens.append(_make_numeral(s[i:j]))
            i = j
        elif (
            c in "+-"
            and i + 1 < n
            and (_is_digit(s[i + 1]) or (s[i + 1] == "." and i + 2 < n and _is_digit(s[i + 2])))
            and _signed_literal_allowed(tokens)
        ):
            j = _scan_numeral(s, i + 1)
            value = _make_numeral(s[i + 1:j])
            tokens.append(-value if c == "-" else value)
            i = j
        elif c.isalpha() or c == "_":
            j = i + 1
            while j < n and (s[j].isalnum() or s[j] == "_"):
                j += 1
            tokens.append(s[i:j])
            i = j
        elif s[i:i + 2] in TWO_CHAR_OPERATORS:
            tokens.append(s[i:i + 2])
            i += 2
        elif c in DELIMITERS or c in OPERATOR_CHARS:
            tokens.append(c)
            i += 1
        else:
            raise SyntaxError(f"'{c}' is not a token")
    return tokens


def next_token(src):
    """Consume and return the next token of the buffer."""
    token = src.current()
    if token is None:
        raise SyntaxError("Incomplete expression")
    src.pop()
    return token


def _is_numeral(token):
    return isinstance(token, (int, float))


def _is_name(token):
    return (
        isinstance(token, str)
        and token not in DELIMITERS
        and token not in KEYWORDS
    )


def _is_identifier(token):
    return _is_name(token) and (token[0].isalpha() or token[0] == "_")


def _expect(buf, expected):
    token = buf.current()
    if token is None:
        raise SyntaxError("Incomplete expression")
    if token != expected:
        raise SyntaxError(f"Expected '{expected}' but found '{token}'")
    buf.pop()


def _parse_expr(buf):
    expr = _parse_primary(buf)
    while buf.current() == "(":
        buf.pop()
        operands = _parse_operands(buf)
        expr = CallExpr(expr, operands)
    return expr


def _parse_operands(buf):
    operands = []
    if buf.current() == ")":
        buf.pop()
        return operands
    while True:
        operands.append(_parse_expr(buf))
        if buf.current() == ",":
            buf.pop()
        else:
            _expect(buf, ")")
            return operands


def _parse_primary(buf):
    token = next_token(buf)
    if token == "lambda":
        return _parse_lambda(buf)
    if _is_numeral(token):
        return Literal(token)
    if token == "(":
        expr = _parse_expr(buf)
        _expect(buf, ")")
        return expr
    if _is_name(token):
        return Name(token)
    raise SyntaxError(f"Unexpected token '{token}'")


def _parse_lambda(buf):
    parameters = []
    if buf.current() != ":":
        while True:
            name = next_token(buf)
            if not _is_identifier(name):
                raise SyntaxError(f"'{name}' is not a valid parameter name")
            if name in parameters:
                raise SyntaxError(f"Duplicate parameter '{name}'")
            parameters.append(name)
            if buf.current() == ",":
                buf.pop()
            else:
                break
    _expect(buf, ":")
    body = _parse_expr(buf)
    return LambdaExpr(parameters, body)


def read(s):
    """Tokenize the string and parse exactly one expression from it."""
    buf = Buffer(tokenize(s))
    expr = _parse_expr(buf)
    if buf.has_more():
        raise SyntaxError(f"Unexpected token '{buf.current()}' after expression")
    return expr
