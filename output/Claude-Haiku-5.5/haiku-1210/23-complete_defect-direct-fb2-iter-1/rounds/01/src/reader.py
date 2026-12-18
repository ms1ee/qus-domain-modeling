"""Lexical analyzer (tokenizer) and syntax analyzer (parser)."""

import re
import string

from src.buffer import Buffer
from src.expr import CallExpr, LambdaExpr, Literal, Name

DELIMITERS = ("(", ")", ",", ":")
KEYWORDS = ("lambda",)

_IDENT_START = string.ascii_letters + "_"
_IDENT_CHARS = string.ascii_letters + string.digits + "_"
_DIGITS = string.digits
_NUMERAL_RE = re.compile(
    r"-?(?:[0-9]+\.[0-9]*|\.[0-9]+|[0-9]+)(?:[eE][+-]?[0-9]+)?"
)


def _parse_numeral(text):
    """Convert numeral text into an int or float, or raise SyntaxError."""
    if not _NUMERAL_RE.fullmatch(text):
        raise SyntaxError(f"'{text}' is not a numeral")
    if any(c in text for c in ".eE"):
        return float(text)
    return int(text)


def _scan_numeral(s, i):
    """Return the end index of the numeral starting at index i."""
    n = len(s)
    j = i
    if s[j] == "-":
        j += 1
    while j < n and s[j] in _DIGITS:
        j += 1
    if j < n and s[j] == ".":
        j += 1
        while j < n and s[j] in _DIGITS:
            j += 1
    if j < n and s[j] in "eE":
        k = j + 1
        if k < n and s[k] in "+-":
            k += 1
        if k < n and s[k] in _DIGITS:
            while k < n and s[k] in _DIGITS:
                k += 1
            j = k
    # Consume any trailing malformed characters so the whole text is reported.
    while j < n and (s[j] in _IDENT_CHARS or s[j] == "."):
        j += 1
    return j


def _negative_allowed(tokens):
    """A minus sign may start a negative literal only where a value cannot precede it."""
    if not tokens:
        return True
    last = tokens[-1]
    return isinstance(last, str) and ((last in DELIMITERS and last != ")") or last == "lambda")


def tokenize(s):
    """Split a string into tokens.

    Numeral tokens are returned as Python numbers; every other token is a str.
    """
    tokens = []
    i = 0
    n = len(s)
    while i < n:
        ch = s[i]
        if ch.isspace():
            i += 1
        elif ch in DELIMITERS:
            tokens.append(ch)
            i += 1
        elif ch in _IDENT_START:
            j = i + 1
            while j < n and s[j] in _IDENT_CHARS:
                j += 1
            tokens.append(s[i:j])
            i = j
        elif ch in _DIGITS or ch == "." or (
            ch == "-"
            and i + 1 < n
            and (s[i + 1] in _DIGITS or s[i + 1] == ".")
            and _negative_allowed(tokens)
        ):
            j = _scan_numeral(s, i)
            tokens.append(_parse_numeral(s[i:j]))
            i = j
        else:
            raise SyntaxError(f"'{ch}' is not a token")
    return tokens


def next_token(src: Buffer):
    """Consume and return the next token from the buffer."""
    if not src.has_more():
        raise SyntaxError("Incomplete expression")
    return src.pop()


def _is_numeral(token):
    return isinstance(token, (int, float))


def _is_name(token):
    return isinstance(token, str) and token not in DELIMITERS and token not in KEYWORDS


def _expect(src, expected):
    token = next_token(src)
    if token != expected:
        raise SyntaxError(f"Expected '{expected}' but got '{token}'")


def _parse_lambda(src):
    """Parse the part of a lambda expression after the 'lambda' keyword."""
    parameters = []
    token = next_token(src)
    if token == ":":
        return LambdaExpr(parameters, _parse_expr(src))
    while True:
        if not _is_name(token):
            raise SyntaxError(f"'{token}' is not a valid parameter name")
        if token in parameters:
            raise SyntaxError(f"Duplicate parameter '{token}'")
        parameters.append(token)
        token = next_token(src)
        if token == ":":
            break
        if token != ",":
            raise SyntaxError(f"Unexpected token '{token}' in parameter list")
        token = next_token(src)
    return LambdaExpr(parameters, _parse_expr(src))


def _parse_operands(src):
    """Parse call operands; the opening '(' has already been consumed."""
    operands = []
    if src.current() == ")":
        src.pop()
        return operands
    while True:
        operands.append(_parse_expr(src))
        token = next_token(src)
        if token == ")":
            return operands
        if token != ",":
            raise SyntaxError(f"Unexpected token '{token}' in argument list")


def _parse_expr(src):
    """Parse one expression from the buffer."""
    token = next_token(src)
    if _is_numeral(token):
        expr = Literal(token)
    elif token == "lambda":
        expr = _parse_lambda(src)
    elif token == "(":
        expr = _parse_expr(src)
        _expect(src, ")")
    elif _is_name(token):
        expr = Name(token)
    else:
        raise SyntaxError(f"Unexpected token '{token}'")
    while src.has_more() and src.current() == "(":
        src.pop()
        operands = _parse_operands(src)
        expr = CallExpr(expr, operands)
    return expr


def read(s: str):
    """Tokenize the string and parse exactly one expression from it."""
    tokens = tokenize(s)
    src = Buffer(tokens)
    expr = _parse_expr(src)
    if src.has_more():
        raise SyntaxError(f"Unexpected token '{src.current()}'")
    return expr
