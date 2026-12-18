"""Lexical analysis and syntactic analysis for PyCombinator.

Surface syntax (Python-like):
    literal          1, -2, 3.5
    name             add, _x
    call             add(1, 2), f(), (fn x: x)(3)
    grouping         (expr)
    lambda           fn: expr,  fn x: expr,  fn x, y: expr
                     (keyword 'lambda' is accepted as a synonym of 'fn')
"""

import re

from src.buffer import Buffer
from src.expr import Literal, Name, CallExpr, LambdaExpr

DELIMITERS = ("(", ")", ",", ":")
LAMBDA_KEYWORDS = ("lambda", "fn")
KEYWORDS = LAMBDA_KEYWORDS

_DIGITS = "0123456789"
_INT_PATTERN = re.compile(r"-?[0-9]+")
_FLOAT_PATTERN = re.compile(r"-?(?:[0-9]+\.[0-9]*|\.[0-9]+)")


def _is_name_start(c):
    return c.isascii() and (c.isalpha() or c == "_")


def _is_name_char(c):
    return c.isascii() and (c.isalnum() or c == "_")


def _is_numeral_char(c):
    return c.isascii() and (c.isalnum() or c in "._")


def _is_numeral_start(s, i):
    c = s[i]
    n = len(s)
    if c in _DIGITS:
        return True
    if c == "-" and i + 1 < n and (s[i + 1] in _DIGITS or s[i + 1] == "."):
        return True
    if c == "." and i + 1 < n and s[i + 1] in _DIGITS:
        return True
    return False


def _parse_numeral(text):
    if _INT_PATTERN.fullmatch(text):
        return int(text)
    if _FLOAT_PATTERN.fullmatch(text):
        return float(text)
    raise SyntaxError(f"'{text}' is not a numeral")


def tokenize(s):
    """Convert a string into a list of tokens.

    Numeral tokens are Python numbers (int or float); every other token is a str.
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
        if _is_name_start(c):
            j = i + 1
            while j < n and _is_name_char(s[j]):
                j += 1
            tokens.append(s[i:j])
            i = j
            continue
        if _is_numeral_start(s, i):
            j = i + 1
            while j < n and _is_numeral_char(s[j]):
                j += 1
            tokens.append(_parse_numeral(s[i:j]))
            i = j
            continue
        raise SyntaxError(f"'{c}' is not a token")
    return tokens


def next_token(src: Buffer):
    """Consume and return the next token from the buffer.

    Raises SyntaxError("Incomplete expression") if the input has ended.
    """
    if src.current() is None:
        raise SyntaxError("Incomplete expression")
    return src.pop()


def _is_parameter(tok):
    return (
        isinstance(tok, str)
        and tok.isidentifier()
        and tok not in KEYWORDS
        and tok not in DELIMITERS
    )


def _read_lambda(src):
    """Parse a lambda after its keyword has been consumed."""
    params = []
    if src.current() == ":":
        next_token(src)
    else:
        while True:
            tok = next_token(src)
            if not _is_parameter(tok):
                raise SyntaxError(f"'{tok}' is not a parameter name")
            if tok in params:
                raise SyntaxError(f"Duplicate parameter '{tok}'")
            params.append(tok)
            sep = next_token(src)
            if sep == ":":
                break
            if sep != ",":
                raise SyntaxError(f"Expected ',' or ':' but got '{sep}'")
    body = _read_expr(src)
    return LambdaExpr(params, body)


def _read_atom(src):
    """Parse a literal, a name, or a parenthesized expression."""
    tok = next_token(src)
    if isinstance(tok, (int, float)):
        return Literal(tok)
    if tok == "(":
        expr = _read_expr(src)
        closing = next_token(src)
        if closing != ")":
            raise SyntaxError(f"Expected ')' but got '{closing}'")
        return expr
    if tok in (")", ",", ":"):
        raise SyntaxError(f"Unexpected '{tok}'")
    if tok in LAMBDA_KEYWORDS:
        raise SyntaxError(f"Unexpected '{tok}'")
    return Name(tok)


def _read_postfix(src):
    """Parse an atom followed by zero or more call suffixes: f(a, b)(c)."""
    expr = _read_atom(src)
    while src.current() == "(":
        next_token(src)
        operands = []
        if src.current() is None:
            raise SyntaxError("Incomplete expression")
        if src.current() == ")":
            next_token(src)
        else:
            while True:
                operands.append(_read_expr(src))
                sep = next_token(src)
                if sep == ")":
                    break
                if sep != ",":
                    raise SyntaxError(f"Expected ',' or ')' but got '{sep}'")
        expr = CallExpr(expr, operands)
    return expr


def _read_expr(src):
    """Parse one expression from the buffer."""
    head = src.current()
    if head is None:
        raise SyntaxError("Incomplete expression")
    if head in LAMBDA_KEYWORDS:
        next_token(src)
        return _read_lambda(src)
    return _read_postfix(src)


def read(s: str):
    """Tokenize the string and parse one expression from it."""
    src = Buffer(tokenize(s))
    return _read_expr(src)
