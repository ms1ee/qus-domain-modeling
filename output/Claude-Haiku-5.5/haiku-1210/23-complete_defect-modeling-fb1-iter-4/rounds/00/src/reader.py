"""Lexer and parser for PyCombinator."""

import re

from src.buffer import Buffer
from src.expr import CallExpr, LambdaExpr, Literal, Name

DELIMITERS = ("(", ")", ",", ":")
WHITESPACE = " \t\r\n\f\v"
KEYWORDS = ("lambda",)

_NUMERAL_PATTERN = re.compile(r"\d+(\.\d*)?|\.\d+")


def _is_ascii_digit(ch):
    return "0" <= ch <= "9"


def _is_ascii_letter(ch):
    return ("a" <= ch <= "z") or ("A" <= ch <= "Z")


def _is_ident_start(ch):
    return _is_ascii_letter(ch) or ch == "_"


def _is_ident_char(ch):
    return _is_ident_start(ch) or _is_ascii_digit(ch)


def _is_numeral_char(ch):
    return ch == "." or _is_ident_char(ch)


def tokenize(s):
    """Convert a string into tokens.

    Numerals become Python int/float values; every other token is a str.
    """
    tokens = []
    i = 0
    n = len(s)
    while i < n:
        ch = s[i]
        if ch in WHITESPACE:
            i += 1
        elif ch in DELIMITERS:
            tokens.append(ch)
            i += 1
        elif _is_ascii_digit(ch) or (
            ch == "." and i + 1 < n and _is_ascii_digit(s[i + 1])
        ):
            j = i
            while j < n and _is_numeral_char(s[j]):
                j += 1
            word = s[i:j]
            if _NUMERAL_PATTERN.fullmatch(word) is None:
                raise SyntaxError(f"'{word}' is not a numeral")
            tokens.append(float(word) if "." in word else int(word))
            i = j
        elif _is_ident_start(ch):
            j = i
            while j < n and _is_ident_char(s[j]):
                j += 1
            tokens.append(s[i:j])
            i = j
        else:
            raise SyntaxError(f"'{ch}' is not a token")
    return tokens


def next_token(src):
    """Consume and return the next token of the buffer.

    Raises SyntaxError if the input has ended.
    """
    if src.current() is None:
        raise SyntaxError("Incomplete expression")
    return src.pop()


def _is_number(token):
    return isinstance(token, (int, float)) and not isinstance(token, bool)


def _is_identifier(token):
    return (
        isinstance(token, str)
        and token != ""
        and token not in DELIMITERS
        and token not in KEYWORDS
    )


def _unexpected(token):
    return SyntaxError(f"Unexpected token '{token}'")


def _parse_expression(src):
    token = next_token(src)
    if _is_number(token):
        expr = Literal(token)
    elif token == "lambda":
        return _parse_lambda(src)
    elif token == "(":
        expr = _parse_expression(src)
        closing = next_token(src)
        if closing != ")":
            raise _unexpected(closing)
    elif _is_identifier(token):
        expr = Name(token)
    else:
        raise _unexpected(token)

    # Postfix call expressions: operator(args...)
    while src.current() == "(":
        src.pop()
        expr = CallExpr(expr, _parse_operands(src))
    return expr


def _parse_operands(src):
    operands = []
    if src.current() == ")":
        src.pop()
        return operands
    while True:
        operands.append(_parse_expression(src))
        token = next_token(src)
        if token == ")":
            return operands
        if token != ",":
            raise _unexpected(token)


def _parse_lambda(src):
    parameters = []
    token = next_token(src)
    if token != ":":
        while True:
            if not _is_identifier(token):
                raise _unexpected(token)
            parameters.append(token)
            token = next_token(src)
            if token == ":":
                break
            if token != ",":
                raise _unexpected(token)
            token = next_token(src)
    body = _parse_expression(src)
    return LambdaExpr(parameters, body)


def read(s):
    """Tokenize the string and parse exactly one expression from it."""
    src = Buffer(tokenize(s))
    expr = _parse_expression(src)
    if src.has_more():
        raise _unexpected(src.current())
    return expr
