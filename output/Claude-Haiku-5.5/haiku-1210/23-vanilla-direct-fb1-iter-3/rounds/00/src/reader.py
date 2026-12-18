"""Lexical analysis (tokenize) and syntax analysis (parse) of PyCombinator code."""
import re
import string

from src.buffer import Buffer
from src.expr import Literal, Name, CallExpr, LambdaExpr

_IDENT_START = string.ascii_letters + "_"
_IDENT_CHARS = _IDENT_START + string.digits
_DIGITS = string.digits
_NUMERAL_RE = re.compile(r"-?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)")
_PUNCTUATION = "(),:"
_RESERVED = frozenset(["(", ")", ",", ":", "lambda"])


def _parse_numeral(text):
    """Convert numeral text into a Python int or float."""
    if _NUMERAL_RE.fullmatch(text) is None:
        raise SyntaxError(f"'{text}' is not a numeral")
    if "." in text:
        return float(text)
    return int(text)


def tokenize(s):
    """Split a string into tokens.

    Numeral tokens are returned as Python numbers; every other token is a str.
    """
    tokens = []
    i = 0
    n = len(s)
    while i < n:
        c = s[i]
        if c.isspace():
            i += 1
        elif c in _PUNCTUATION:
            tokens.append(c)
            i += 1
        elif (c in _DIGITS
              or (c == "." and i + 1 < n and s[i + 1] in _DIGITS)
              or (c == "-" and i + 1 < n and s[i + 1] in _DIGITS)):
            j = i + 1
            while j < n and (s[j] in _IDENT_CHARS or s[j] == "."):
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


def next_token(src):
    """Consume and return the next token from the buffer.

    Raises SyntaxError("Incomplete expression") when the input is exhausted.
    """
    if src.current() is None:
        raise SyntaxError("Incomplete expression")
    return src.pop()


def _is_numeral(token):
    return isinstance(token, (int, float))


def _is_name(token):
    return (isinstance(token, str)
            and token not in _RESERVED
            and len(token) > 0
            and token[0] in _IDENT_START)


def _read_operands(src):
    """Read call operands after an opening parenthesis up to the closing one."""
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
    """Read the parameter list and body of a lambda expression."""
    parameters = []
    if src.current() == ":":
        src.pop()
    else:
        while True:
            name = next_token(src)
            if not _is_name(name):
                raise SyntaxError(f"'{name}' is not a valid parameter name")
            if name in parameters:
                raise SyntaxError(f"Duplicate parameter '{name}'")
            parameters.append(name)
            token = next_token(src)
            if token == ":":
                break
            if token != ",":
                raise SyntaxError(f"Expected ',' or ':' but got '{token}'")
    body = _read_expr(src)
    return LambdaExpr(parameters, body)


def _read_expr(src):
    """Parse one expression from the buffer."""
    token = next_token(src)
    if _is_numeral(token):
        expr = Literal(token)
    elif token == "lambda":
        expr = _read_lambda(src)
    elif token == "(":
        expr = _read_expr(src)
        closing = next_token(src)
        if closing != ")":
            raise SyntaxError(f"Expected ')' but got '{closing}'")
    elif _is_name(token):
        expr = Name(token)
    else:
        raise SyntaxError(f"Unexpected token '{token}'")

    while src.current() == "(":
        src.pop()
        operands = _read_operands(src)
        expr = CallExpr(expr, operands)
    return expr


def read(s):
    """Tokenize the string and parse exactly one expression from it."""
    src = Buffer(tokenize(s))
    expr = _read_expr(src)
    if src.current() is not None:
        raise SyntaxError(f"Unexpected token '{src.current()}'")
    return expr
