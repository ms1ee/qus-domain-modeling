"""Lexical and syntactic analysis for PyCombinator."""

from src.buffer import Buffer
from src.expr import Literal, Name, CallExpr, LambdaExpr

DIGITS = "0123456789"
DELIMITERS = "(),:"


def _parse_numeral(text):
    """Convert numeral text to a Python int or float."""
    try:
        return int(text)
    except ValueError:
        pass
    try:
        return float(text)
    except ValueError:
        raise SyntaxError(f"'{text}' is not a numeral")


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
            continue
        if c in DELIMITERS:
            tokens.append(c)
            i += 1
            continue
        starts_numeral = c in DIGITS or (
            c in "-." and i + 1 < n and (s[i + 1] in DIGITS or s[i + 1] == ".")
        )
        if starts_numeral:
            j = i + 1
            while j < n and (s[j].isalnum() or s[j] in "._"):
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


def next_token(src: Buffer):
    """Consume and return the next token of the buffer."""
    if not src.has_more():
        raise SyntaxError("Incomplete expression")
    return src.pop()


def _is_numeral(tok):
    return isinstance(tok, (int, float)) and not isinstance(tok, bool)


def _is_name(tok):
    return (
        isinstance(tok, str)
        and tok != "lambda"
        and len(tok) > 0
        and (tok[0].isalpha() or tok[0] == "_")
    )


def _unexpected(tok):
    return SyntaxError(f"Unexpected token '{tok}'")


def _parse_atom(src):
    tok = next_token(src)
    if _is_numeral(tok):
        return Literal(tok)
    if tok == "lambda":
        params = []
        tok = next_token(src)
        if tok != ":":
            while True:
                if not _is_name(tok):
                    raise _unexpected(tok)
                params.append(tok)
                tok = next_token(src)
                if tok == ":":
                    break
                if tok != ",":
                    raise _unexpected(tok)
                tok = next_token(src)
        body = _parse_expr(src)
        return LambdaExpr(params, body)
    if tok == "(":
        expr = _parse_expr(src)
        closing = next_token(src)
        if closing != ")":
            raise _unexpected(closing)
        return expr
    if _is_name(tok):
        return Name(tok)
    raise _unexpected(tok)


def _parse_expr(src):
    expr = _parse_atom(src)
    while src.has_more() and src.current() == "(":
        src.pop()
        operands = []
        if src.has_more() and src.current() == ")":
            src.pop()
        else:
            while True:
                operands.append(_parse_expr(src))
                tok = next_token(src)
                if tok == ")":
                    break
                if tok != ",":
                    raise _unexpected(tok)
        expr = CallExpr(expr, operands)
    return expr


def read(s: str):
    """Tokenize the string and parse one expression from it."""
    src = Buffer(tokenize(s))
    return _parse_expr(src)
