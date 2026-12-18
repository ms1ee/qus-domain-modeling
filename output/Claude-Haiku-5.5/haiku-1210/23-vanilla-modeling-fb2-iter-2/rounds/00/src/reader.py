"""Lexical analysis and parsing of PyCombinator source text."""

from src.buffer import Buffer
from src.expr import Literal, Name, CallExpr, LambdaExpr

DIGITS = "0123456789"
DELIMITERS = "(),:"
KEYWORDS = ("lambda",)


def _parse_numeral(text):
    try:
        return int(text)
    except ValueError:
        pass
    try:
        return float(text)
    except ValueError:
        pass
    raise SyntaxError(f"'{text}' is not a numeral")


def tokenize(s):
    """Split source text into tokens.

    Numerals become Python numbers; every other token becomes a str.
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
        starts_numeral = (
            c in DIGITS
            or c == "."
            or (c == "-" and i + 1 < n and (s[i + 1] in DIGITS or s[i + 1] == "."))
        )
        if starts_numeral:
            j = i + 1
            while j < n and (s[j] in DIGITS or s[j].isalpha() or s[j] == "."):
                j += 1
            tokens.append(_parse_numeral(s[i:j]))
            i = j
            continue
        if c.isalpha() or c == "_":
            j = i + 1
            while j < n and (s[j].isalnum() or s[j] == "_"):
                j += 1
            tokens.append(s[i:j])
            i = j
            continue
        raise SyntaxError(f"'{c}' is not a token")
    return tokens


def _take(src):
    if not src.has_more():
        raise SyntaxError("Incomplete expression")
    return src.pop()


def _unexpected(tok):
    return SyntaxError(f"Unexpected token '{tok}'")


def _is_number(tok):
    return isinstance(tok, (int, float)) and not isinstance(tok, bool)


def _is_name(tok):
    return isinstance(tok, str) and tok.isidentifier() and tok not in KEYWORDS


def _parse_params(src):
    params = []
    if src.has_more() and src.current() == ":":
        src.pop()
        return params
    while True:
        tok = _take(src)
        if not _is_name(tok):
            raise _unexpected(tok)
        params.append(tok)
        sep = _take(src)
        if sep == ":":
            return params
        if sep != ",":
            raise _unexpected(sep)


def _parse_operands(src):
    operands = []
    if src.has_more() and src.current() == ")":
        src.pop()
        return operands
    while True:
        operands.append(next_token(src))
        tok = _take(src)
        if tok == ")":
            return operands
        if tok != ",":
            raise _unexpected(tok)


def _parse_primary(src):
    tok = _take(src)
    if _is_number(tok):
        return Literal(tok)
    if tok == "(":
        expr = next_token(src)
        close = _take(src)
        if close != ")":
            raise _unexpected(close)
        return expr
    if tok == "lambda":
        params = _parse_params(src)
        body = next_token(src)
        return LambdaExpr(params, body)
    if _is_name(tok):
        return Name(tok)
    raise _unexpected(tok)


def next_token(src: Buffer):
    """Parse one expression from the buffer, consuming its tokens."""
    expr = _parse_primary(src)
    while src.has_more() and src.current() == "(":
        src.pop()
        operands = _parse_operands(src)
        expr = CallExpr(expr, operands)
    return expr


def read(s: str):
    """Tokenize the string and parse one expression from it."""
    return next_token(Buffer(tokenize(s)))
