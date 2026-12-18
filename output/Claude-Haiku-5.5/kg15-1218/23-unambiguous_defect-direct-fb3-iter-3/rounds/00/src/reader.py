"""Lexical and syntactic analysis for PyCombinator.

Grammar (informal):

    expr      := primary ( '(' [ expr ( ',' expr )* ] ')' )*
    primary   := NUMBER | NAME | '(' expr ')' | lambda_expr
    lambda_expr := 'lambda' [ NAME ( ',' NAME )* ] ':' expr
"""

import string

from src.buffer import Buffer
from src.expr import Literal, Name, CallExpr, LambdaExpr

DELIMITERS = ("(", ")", ",", ":")
KEYWORDS = ("lambda",)

_DIGITS = string.digits
_NUMERAL_START = string.digits + "."
_NUMERAL_CHARS = string.ascii_letters + string.digits + "."
_IDENT_START = string.ascii_letters + "_"
_IDENT_CHARS = string.ascii_letters + string.digits + "_"


def _parse_numeral(text):
    """Convert numeral text into an int or float, or raise SyntaxError."""
    try:
        return int(text)
    except ValueError:
        pass
    try:
        return float(text)
    except ValueError:
        raise SyntaxError(f"'{text}' is not a numeral") from None


def tokenize(s):
    """Split a string into tokens.

    Numeral tokens are returned as Python numbers, every other token as str.
    Whitespace is skipped.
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
        elif c in _NUMERAL_START:
            j = i + 1
            while j < n and s[j] in _NUMERAL_CHARS:
                j += 1
            tokens.append(_parse_numeral(s[i:j]))
            i = j
        elif c in _IDENT_START:
            j = i + 1
            while j < n and s[j] in _IDENT_CHARS:
                j += 1
            tokens.append(s[i:j])
            i = j
        else:
            raise SyntaxError(f"'{c}' is not a token")
    return tokens


def next_token(src: Buffer):
    """Consume and return the next token from src.

    Raises SyntaxError("Incomplete expression") if no tokens remain.
    """
    if not src.has_more():
        raise SyntaxError("Incomplete expression")
    return src.pop()


def _is_identifier(token):
    return isinstance(token, str) and token not in DELIMITERS and token not in KEYWORDS


def _unexpected(token):
    return SyntaxError(f"Unexpected token '{token}'")


def _read_primary(src):
    token = next_token(src)
    if isinstance(token, (int, float)):
        return Literal(token)
    if token == "lambda":
        return _read_lambda(src)
    if token == "(":
        expr = read_expr(src)
        close = next_token(src)
        if close != ")":
            raise _unexpected(close)
        return expr
    if _is_identifier(token):
        return Name(token)
    raise _unexpected(token)


def _read_operands(src):
    """Read call operands after '(' has been consumed, through the closing ')'."""
    operands = []
    if src.current() == ")":
        src.pop()
        return operands
    while True:
        operands.append(read_expr(src))
        token = next_token(src)
        if token == ")":
            return operands
        if token != ",":
            raise _unexpected(token)


def _read_lambda(src):
    """Read a lambda expression after the 'lambda' keyword has been consumed."""
    parameters = []
    if src.current() != ":":
        while True:
            token = next_token(src)
            if not _is_identifier(token):
                raise _unexpected(token)
            if token in parameters:
                raise SyntaxError(f"Duplicate parameter '{token}'")
            parameters.append(token)
            if src.current() == ",":
                src.pop()
                continue
            break
    colon = next_token(src)
    if colon != ":":
        raise _unexpected(colon)
    body = read_expr(src)
    return LambdaExpr(parameters, body)


def read_expr(src: Buffer):
    """Parse one expression from the buffer, consuming its tokens."""
    expr = _read_primary(src)
    while src.current() == "(":
        src.pop()
        operands = _read_operands(src)
        expr = CallExpr(expr, operands)
    return expr


def read(s: str):
    """Tokenize the string and parse exactly one expression from it."""
    buf = Buffer(tokenize(s))
    expr = read_expr(buf)
    if buf.has_more():
        raise _unexpected(buf.current())
    return expr
