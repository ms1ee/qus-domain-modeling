"""Lexical and syntactic analysis for PyCombinator."""

import re

from src.buffer import Buffer
from src.expr import Literal, Name, CallExpr, LambdaExpr

DELIMITERS = ("(", ")", ",", ":")
LAMBDA_KEYWORDS = ("fn", "lambda")
_NUMERAL_RE = re.compile(r"-?(\d+(\.\d*)?|\.\d+)")


def _is_digit(c):
    return c in "0123456789"


def _is_name_start(c):
    return c.isascii() and (c.isalpha() or c == "_")


def _is_name_char(c):
    return c.isascii() and (c.isalnum() or c == "_")


def _starts_numeral(s, i):
    c = s[i]
    n = len(s)
    if _is_digit(c):
        return True
    if c == "-":
        return i + 1 < n and (_is_digit(s[i + 1]) or s[i + 1] == ".")
    if c == ".":
        return i + 1 < n and _is_digit(s[i + 1])
    return False


def tokenize(s):
    """Convert a string into a list of tokens.

    Numerals become Python numbers (int or float); every other token is a str.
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
        elif _starts_numeral(s, i):
            j = i
            if s[j] == "-":
                j += 1
            while j < n and (_is_name_char(s[j]) or s[j] == "."):
                j += 1
            text = s[i:j]
            if not _NUMERAL_RE.fullmatch(text):
                raise SyntaxError(f"'{text}' is not a numeral")
            tokens.append(float(text) if "." in text else int(text))
            i = j
        elif _is_name_start(c):
            j = i
            while j < n and _is_name_char(s[j]):
                j += 1
            tokens.append(s[i:j])
            i = j
        else:
            raise SyntaxError(f"'{c}' is not a token")
    return tokens


def next_token(src):
    """Consume and return the next token of the buffer."""
    if not src.has_more():
        raise SyntaxError("Incomplete expression")
    return src.pop()


def _is_number(tok):
    return isinstance(tok, (int, float)) and not isinstance(tok, bool)


def _is_name(tok):
    return (isinstance(tok, str) and tok not in DELIMITERS
            and tok not in LAMBDA_KEYWORDS)


def _expect(src, delim):
    tok = next_token(src)
    if tok != delim:
        raise SyntaxError(f"Unexpected token '{tok}'")


def _scan(src):
    """Parse one expression from the buffer."""
    tok = next_token(src)
    if _is_number(tok):
        expr = Literal(tok)
    elif tok == "(":
        expr = _scan(src)
        _expect(src, ")")
    elif isinstance(tok, str) and tok in LAMBDA_KEYWORDS:
        return _scan_lambda(src)
    elif _is_name(tok):
        expr = Name(tok)
    else:
        raise SyntaxError(f"Unexpected token '{tok}'")
    return _scan_calls(src, expr)


def _scan_calls(src, expr):
    """Parse any number of call suffixes following a primary expression."""
    while src.current() == "(":
        src.pop()
        operands = []
        if src.current() == ")":
            src.pop()
        else:
            while True:
                operands.append(_scan(src))
                tok = next_token(src)
                if tok == ")":
                    break
                if tok != ",":
                    raise SyntaxError(f"Unexpected token '{tok}'")
        expr = CallExpr(expr, operands)
    return expr


def _scan_lambda(src):
    """Parse 'fn [params]: body' after the keyword has been consumed."""
    params = []
    tok = next_token(src)
    if tok != ":":
        while True:
            if not _is_name(tok):
                raise SyntaxError(f"Unexpected token '{tok}'")
            params.append(tok)
            tok = next_token(src)
            if tok == ":":
                break
            if tok != ",":
                raise SyntaxError(f"Unexpected token '{tok}'")
            tok = next_token(src)
    body = _scan(src)
    return LambdaExpr(params, body)


def read(s):
    """Tokenize the string and parse one expression from it."""
    src = Buffer(tokenize(s))
    return _scan(src)
