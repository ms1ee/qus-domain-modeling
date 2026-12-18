"""Lexical analysis and syntactic analysis for PyCombinator."""
import re

from src.buffer import Buffer
from src.expr import CallExpr, Expr, LambdaExpr, Literal, Name

DIGITS = "0123456789"
LETTERS = "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ"
DELIMITERS = "(),:"
KEYWORDS = ("lambda", "fn")

_NUMERAL_RE = re.compile(r"-?[0-9]+(\.[0-9]+)?")


def _is_digit(c):
    return c in DIGITS


def _is_name_start(c):
    return c in LETTERS or c == "_"


def _is_name_char(c):
    return c in LETTERS or c in DIGITS or c == "_"


def _parse_numeral(text):
    """Convert a numeral text into a Python number, or raise SyntaxError."""
    if _NUMERAL_RE.fullmatch(text) is None:
        raise SyntaxError(f"'{text}' is not a numeral")
    if "." in text:
        return float(text)
    return int(text)


def tokenize(s):
    """Split the string into tokens.

    Numeral tokens become Python numbers; every other token becomes a str.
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
        if _is_digit(c) or (c == "-" and i + 1 < n and _is_digit(s[i + 1])):
            j = i + 1
            while j < n and (_is_name_char(s[j]) or s[j] == "."):
                j += 1
            tokens.append(_parse_numeral(s[i:j]))
            i = j
            continue
        if _is_name_start(c):
            j = i + 1
            while j < n and _is_name_char(s[j]):
                j += 1
            tokens.append(s[i:j])
            i = j
            continue
        raise SyntaxError(f"'{c}' is not a token")
    return tokens


def next_token(src):
    """Consume and return the next token of the buffer.

    Raises SyntaxError if the buffer is exhausted.
    """
    if not src.has_more():
        raise SyntaxError("Incomplete expression")
    return src.pop()


def _is_numeral(tok):
    return isinstance(tok, (int, float)) and not isinstance(tok, bool)


def _is_identifier(tok):
    return (
        isinstance(tok, str)
        and tok not in DELIMITERS
        and tok not in KEYWORDS
        and tok != ""
    )


def _expect(src, expected):
    tok = next_token(src)
    if tok != expected:
        raise SyntaxError(f"Expected '{expected}' but got '{tok}'")


def _read_lambda(src):
    """Parse the parameters and body after a lambda/fn keyword."""
    params = []
    if src.current() != ":":
        while True:
            tok = next_token(src)
            if not _is_identifier(tok):
                raise SyntaxError(f"'{tok}' is not a parameter name")
            params.append(tok)
            if src.current() == ",":
                src.pop()
                continue
            break
    _expect(src, ":")
    body = read_expr(src)
    return LambdaExpr(params, body)


def _read_operands(src):
    """Parse call operands; the opening parenthesis is already consumed."""
    operands = []
    if src.current() == ")":
        src.pop()
        return operands
    while True:
        operands.append(read_expr(src))
        tok = next_token(src)
        if tok == ")":
            break
        if tok == ",":
            continue
        raise SyntaxError(f"Expected ',' or ')' but got '{tok}'")
    return operands


def read_expr(src):
    """Parse one expression from the buffer."""
    tok = next_token(src)
    if _is_numeral(tok):
        base = Literal(tok)
    elif tok == "(":
        base = read_expr(src)
        _expect(src, ")")
    elif tok in KEYWORDS:
        base = _read_lambda(src)
    elif _is_identifier(tok):
        base = Name(tok)
    else:
        raise SyntaxError(f"Unexpected token '{tok}'")

    while src.current() == "(":
        src.pop()
        base = CallExpr(base, _read_operands(src))
    return base


def read(s):
    """Tokenize the string and parse exactly one expression from it."""
    src = Buffer(tokenize(s))
    expr = read_expr(src)
    if src.has_more():
        raise SyntaxError(f"Unexpected token '{src.current()}'")
    return expr
