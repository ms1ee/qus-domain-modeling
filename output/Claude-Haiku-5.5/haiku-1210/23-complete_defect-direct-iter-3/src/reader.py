"""Lexical analysis (tokenize) and syntactic analysis (parse) for PyCombinator."""
import re
import string

from src.buffer import Buffer
from src.expr import Literal, Name, CallExpr, LambdaExpr

_DELIMITERS = "(),:"
_NAME_START = string.ascii_letters + "_"
_NAME_CHARS = string.ascii_letters + string.digits + "_"
_NUMERAL_CHARS = string.ascii_letters + string.digits + "."
_INT_PATTERN = re.compile(r"[0-9]+")
_FLOAT_PATTERN = re.compile(r"[0-9]+\.[0-9]*|\.[0-9]+")
_NAME_PATTERN = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")
_KEYWORD_LAMBDA = "lambda"


def _make_error(message, position):
    """Create a SyntaxError carrying a 1-based column in its offset attribute."""
    error = SyntaxError(message)
    error.offset = position + 1
    return error


def tokenize(s):
    """Split a string into tokens.

    Numerals become Python int/float values, every other token stays a str.
    """
    tokens = []
    i = 0
    n = len(s)
    while i < n:
        c = s[i]
        if c.isspace():
            i += 1
        elif c in _DELIMITERS:
            tokens.append(c)
            i += 1
        elif c in _NAME_START:
            j = i + 1
            while j < n and s[j] in _NAME_CHARS:
                j += 1
            tokens.append(s[i:j])
            i = j
        elif c in string.digits or c == ".":
            j = i + 1
            while j < n and s[j] in _NUMERAL_CHARS:
                j += 1
            text = s[i:j]
            if _INT_PATTERN.fullmatch(text):
                tokens.append(int(text))
            elif _FLOAT_PATTERN.fullmatch(text):
                tokens.append(float(text))
            else:
                raise _make_error(f"'{text}' is not a numeral", i)
            i = j
        else:
            raise _make_error(f"'{c}' is not a token", i)
    return tokens


def next_token(src):
    """Consume and return the next token of the buffer."""
    if not src.has_more():
        raise SyntaxError("Incomplete expression")
    return src.pop()


def _is_name(token):
    return (
        isinstance(token, str)
        and token != _KEYWORD_LAMBDA
        and _NAME_PATTERN.fullmatch(token) is not None
    )


def _expect(src, delimiter):
    token = next_token(src)
    if token != delimiter:
        raise SyntaxError(f"Unexpected token '{token}'")


def _read_expr(src):
    """Parse one expression from the buffer."""
    token = next_token(src)

    if isinstance(token, (int, float)):
        expr = Literal(token)
    elif token == "(":
        expr = _read_expr(src)
        _expect(src, ")")
    elif token == _KEYWORD_LAMBDA:
        parameters = []
        if src.current() != ":":
            while True:
                param = next_token(src)
                if not _is_name(param):
                    raise SyntaxError(f"Unexpected token '{param}'")
                if param in parameters:
                    raise SyntaxError(f"Duplicate parameter '{param}'")
                parameters.append(param)
                if src.current() == ",":
                    next_token(src)
                    continue
                break
        _expect(src, ":")
        body = _read_expr(src)
        return LambdaExpr(parameters, body)
    elif _is_name(token):
        expr = Name(token)
    else:
        raise SyntaxError(f"Unexpected token '{token}'")

    # Call suffixes may chain: f(1)(2)
    while src.current() == "(":
        next_token(src)
        operands = []
        if src.current() != ")":
            while True:
                operands.append(_read_expr(src))
                if src.current() == ",":
                    next_token(src)
                    continue
                break
        _expect(src, ")")
        expr = CallExpr(expr, operands)

    return expr


def read(s):
    """Tokenize the string and parse exactly one expression from it."""
    buf = Buffer(tokenize(s))
    expr = _read_expr(buf)
    if buf.has_more():
        raise SyntaxError(f"Unexpected token '{buf.current()}'")
    return expr
