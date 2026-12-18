"""Lexical analysis (tokenize) and syntax analysis (parse) for PyCombinator."""

from src.buffer import Buffer
from src.expr import Literal, Name, CallExpr, LambdaExpr

DELIMITERS = ("(", ")", ",", ":")
WHITESPACE = " \t\r\n\f\v"
KEYWORDS = ("lambda",)
SIGN_PREFIX_CONTEXT = ("(", ",", ":")

_DIGITS = "0123456789"
_LETTERS = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz"


def _classify(token):
    """Turn a raw word into a numeral (int/float) or a str token."""
    if token in KEYWORDS:
        return token
    first = token[0]
    body = token[1:] if first in "+-" else token
    if body and (body[0] in _DIGITS or body[0] == "."):
        if not token.isascii() or "_" in token:
            raise SyntaxError(f"'{token}' is not a numeral")
        try:
            return int(token)
        except ValueError:
            pass
        try:
            return float(token)
        except ValueError:
            pass
        raise SyntaxError(f"'{token}' is not a numeral")
    for index, ch in enumerate(token):
        valid = ch in _LETTERS or ch == "_" or (index > 0 and ch in _DIGITS)
        if not valid:
            raise SyntaxError(f"'{ch}' is not a token")
    return token


def tokenize(s):
    """Convert a string into a list of tokens.

    Numeral tokens are Python int/float objects; every other token is a str.
    """
    tokens = []
    i = 0
    n = len(s)
    while i < n:
        c = s[i]
        if c in WHITESPACE:
            i += 1
            continue
        if c in DELIMITERS:
            tokens.append(c)
            i += 1
            continue
        j = i
        while j < n and s[j] not in WHITESPACE and s[j] not in DELIMITERS:
            j += 1
        tokens.append(_classify(s[i:j]))
        i = j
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
