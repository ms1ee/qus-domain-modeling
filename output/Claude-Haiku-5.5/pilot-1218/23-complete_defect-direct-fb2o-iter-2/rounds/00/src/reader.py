"""Lexical analysis (tokenize) and syntax analysis (parse) for PyCombinator."""
import re

from src.buffer import Buffer
from src.expr import Literal, Name, CallExpr, LambdaExpr

DELIMITERS = ("(", ")", ",", ":")
KEYWORDS = ("lambda",)

_NUMERAL_RE = re.compile(r"(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?")
_IDENTIFIER_RE = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")
_NUMERAL_RUN_CHARS = set("ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789_.")


def tokenize(s):
    """Convert a string into a list of tokens.

    Numeral tokens are Python int/float objects; every other token is a str.
    """
    tokens = []
    i = 0
    n = len(s)
    while i < n:
        c = s[i]
        if c in " \t\r\n\f\v":
            i += 1
            continue
        if c in DELIMITERS:
            tokens.append(c)
            i += 1
            continue
        if c in "0123456789" or (c == "." and i + 1 < n and s[i + 1] in "0123456789"):
            m = _NUMERAL_RE.match(s, i)
            end = m.end()
            if end < n and s[end] in _NUMERAL_RUN_CHARS:
                j = end
                while j < n and s[j] in _NUMERAL_RUN_CHARS:
                    j += 1
                raise SyntaxError(f"'{s[i:j]}' is not a numeral")
            text = m.group()
            if any(ch in text for ch in ".eE"):
                tokens.append(float(text))
            else:
                tokens.append(int(text))
            i = end
            continue
        if c.isascii() and (c.isalpha() or c == "_"):
            m = _IDENTIFIER_RE.match(s, i)
            tokens.append(m.group())
            i = m.end()
            continue
        raise SyntaxError(f"'{c}' is not a token")
    return tokens


def next_token(src):
    """Consume and return the next token of the buffer.

    Raises SyntaxError("Incomplete expression") if no tokens remain.
    """
    token = src.pop()
    if token is None:
        raise SyntaxError("Incomplete expression")
    return token


def _is_number(token):
    return isinstance(token, (int, float)) and not isinstance(token, bool)


def _is_name(token):
    return (
        isinstance(token, str)
        and len(token) > 0
        and (token[0].isalpha() or token[0] == "_")
        and token not in KEYWORDS
    )


def _read_arguments(src):
    """Read call operands; the opening '(' has already been consumed."""
    operands = []
    if src.current() == ")":
        src.pop()
        return operands
    while True:
        operands.append(_read_expr(src))
        token = next_token(src)
        if token == ")":
            return operands
        if token != ",":
            raise SyntaxError(f"Expected ',' or ')' but got '{token}'")


def _read_lambda(src):
    """Read a lambda expression; the 'lambda' keyword has already been consumed."""
    parameters = []
    token = next_token(src)
    if token != ":":
        while True:
            if not _is_name(token):
                raise SyntaxError(f"'{token}' is not a valid parameter name")
            parameters.append(token)
            token = next_token(src)
            if token == ":":
                break
            if token != ",":
                raise SyntaxError(f"Expected ',' or ':' but got '{token}'")
            token = next_token(src)
    body = _read_expr(src)
    return LambdaExpr(parameters, body)


def _read_primary(src):
    token = next_token(src)
    if _is_number(token):
        return Literal(token)
    if token == "(":
        expr = _read_expr(src)
        closing = next_token(src)
        if closing != ")":
            raise SyntaxError(f"Expected ')' but got '{closing}'")
        return expr
    if token == "lambda":
        return _read_lambda(src)
    if _is_name(token):
        return Name(token)
    raise SyntaxError(f"Unexpected token '{token}'")


def _read_expr(src):
    expr = _read_primary(src)
    while src.current() == "(":
        src.pop()
        expr = CallExpr(expr, _read_arguments(src))
    return expr


def read(s):
    """Tokenize the string and parse exactly one expression from it."""
    src = Buffer(tokenize(s))
    expr = _read_expr(src)
    leftover = src.current()
    if leftover is not None:
        raise SyntaxError(f"Unexpected token '{leftover}' after complete expression")
    return expr
