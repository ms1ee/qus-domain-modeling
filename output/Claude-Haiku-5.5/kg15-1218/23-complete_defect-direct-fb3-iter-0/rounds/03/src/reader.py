"""Lexical analysis (tokenize) and syntax analysis (parse) for PyCombinator."""

import string

from src.buffer import Buffer
from src.expr import CallExpr, LambdaExpr, Literal, Name

DELIMITERS = ("(", ")", ",", ":")
KEYWORDS = ("lambda",)
INCOMPLETE = "Incomplete expression"

_NAME_START = string.ascii_letters + "_"
_NAME_CHARS = string.ascii_letters + string.digits + "_"
_NUMERAL_CHARS = string.ascii_letters + string.digits + "."


def _parse_numeral(text):
    """Convert a numeral text into an int or float, or raise SyntaxError."""
    try:
        return int(text)
    except ValueError:
        pass
    try:
        return float(text)
    except ValueError:
        raise SyntaxError(f"'{text}' is not a numeral")


def _starts_numeral(s, i):
    """Return True if a numeral token begins at position i."""
    n = len(s)
    c = s[i]
    if c in string.digits:
        return True
    if c == "." and i + 1 < n and s[i + 1] in string.digits:
        return True
    if c in "+-":
        if i + 1 < n and s[i + 1] in string.digits:
            return True
        if i + 2 < n and s[i + 1] == "." and s[i + 2] in string.digits:
            return True
    return False


def _scan_numeral(s, i):
    """Return the end index of the numeral starting at position i."""
    n = len(s)
    j = i
    if s[j] in "+-":
        j += 1
    while j < n:
        ch = s[j]
        if ch in "eE" and j + 1 < n and s[j + 1] in "+-":
            j += 2
            continue
        if ch in _NUMERAL_CHARS:
            j += 1
        else:
            break
    return j


def tokenize(s):
    """Split the source string into tokens.

    Numeral tokens are returned as Python numbers; every other token is a str.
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
            j = _scan_numeral(s, i)
            tokens.append(_parse_numeral(s[i:j]))
            i = j
        elif c in _NAME_START:
            j = i
            while j < n and s[j] in _NAME_CHARS:
                j += 1
            tokens.append(s[i:j])
            i = j
        else:
            raise SyntaxError(f"'{c}' is not a token")
    return tokens


def next_token(src: Buffer):
    """Consume and return the next token of the buffer, or None at the end."""
    tok = src.current()
    if tok is not None:
        src.advance()
    return tok


def _is_symbol(tok, text):
    return isinstance(tok, str) and tok == text


def _is_number(tok):
    return isinstance(tok, (int, float)) and not isinstance(tok, bool)


def _is_name(tok):
    return (
        isinstance(tok, str)
        and tok not in DELIMITERS
        and tok not in KEYWORDS
        and len(tok) > 0
        and tok[0] in _NAME_START
    )


def _expect(src, text):
    tok = next_token(src)
    if tok is None:
        raise SyntaxError(INCOMPLETE)
    if not _is_symbol(tok, text):
        raise SyntaxError(f"Expected '{text}' but got '{tok}'")


def _read_lambda(src):
    """Parse the remainder of a lambda expression after the 'lambda' keyword."""
    params = []
    if not _is_symbol(src.current(), ":"):
        while True:
            tok = next_token(src)
            if tok is None:
                raise SyntaxError(INCOMPLETE)
            if not _is_name(tok):
                raise SyntaxError(f"'{tok}' is not a valid parameter name")
            if tok in params:
                raise SyntaxError(f"Duplicate parameter '{tok}'")
            params.append(tok)
            if _is_symbol(src.current(), ","):
                next_token(src)
                continue
            break
    _expect(src, ":")
    body = _read_expr(src)
    return LambdaExpr(params, body)


def _read_primary(src):
    """Parse a literal, name, parenthesized expression or lambda expression."""
    tok = next_token(src)
    if tok is None:
        raise SyntaxError(INCOMPLETE)
    if _is_number(tok):
        return Literal(tok)
    if _is_symbol(tok, "("):
        expr = _read_expr(src)
        _expect(src, ")")
        return expr
    if _is_symbol(tok, "lambda"):
        return _read_lambda(src)
    if _is_name(tok):
        return Name(tok)
    raise SyntaxError(f"Unexpected token '{tok}'")


def _read_expr(src):
    """Parse an expression, including any trailing call suffixes."""
    result = _read_primary(src)
    while _is_symbol(src.current(), "("):
        next_token(src)
        operands = []
        if not _is_symbol(src.current(), ")"):
            operands.append(_read_expr(src))
            while _is_symbol(src.current(), ","):
                next_token(src)
                operands.append(_read_expr(src))
        _expect(src, ")")
        result = CallExpr(result, operands)
    return result


def read(s: str):
    """Tokenize the string and parse exactly one expression from it."""
    src = Buffer(tokenize(s))
    expr = _read_expr(src)
    if src.has_more():
        raise SyntaxError(f"Unexpected token '{src.current()}'")
    return expr
