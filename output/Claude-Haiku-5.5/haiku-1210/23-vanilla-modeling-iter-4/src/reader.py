"""Lexical analysis and parsing of PyCombinator source text."""

import re

from src.buffer import Buffer
from src.expr import Literal, Name, CallExpr, LambdaExpr

DELIMITERS = "(),:"
KEYWORD_LAMBDA = "lambda"
_NUMERAL_RE = re.compile(r"-?(?:\d+\.?\d*|\.\d+)\Z")


def _is_digit(ch):
    return ch is not None and "0" <= ch <= "9"


def _is_ident_start(ch):
    return ch is not None and (("a" <= ch <= "z") or ("A" <= ch <= "Z") or ch == "_")


def _is_ident_char(ch):
    return _is_ident_start(ch) or _is_digit(ch)


def next_token(src):
    """Read the next token from a character Buffer.

    Returns a Python number for numerals, a str for identifiers, keywords and
    delimiters, or None when the input is exhausted.
    """
    while src.has_more() and src.current().isspace():
        src.pop()
    if not src.has_more():
        return None

    ch = src.current()

    if ch in DELIMITERS:
        src.pop()
        return ch

    if _is_ident_start(ch):
        chars = []
        while src.has_more() and _is_ident_char(src.current()):
            chars.append(src.pop())
        return "".join(chars)

    nxt = src.peek(1)
    if _is_digit(ch) or (ch in "-." and (_is_digit(nxt) or nxt == ".")):
        chars = [src.pop()]
        while src.has_more() and (_is_ident_char(src.current()) or src.current() == "."):
            chars.append(src.pop())
        text = "".join(chars)
        if not _NUMERAL_RE.match(text):
            raise SyntaxError(f"'{text}' is not a numeral")
        if "." in text:
            return float(text)
        return int(text)

    raise SyntaxError(f"'{ch}' is not a token")


def tokenize(s):
    """Split a source string into a list of tokens."""
    src = Buffer(s)
    tokens = []
    while True:
        tok = next_token(src)
        if tok is None:
            break
        tokens.append(tok)
    return tokens


def _is_number(tok):
    return isinstance(tok, (int, float)) and not isinstance(tok, bool)


def _is_identifier(tok):
    return (
        isinstance(tok, str)
        and len(tok) > 0
        and _is_ident_start(tok[0])
        and tok != KEYWORD_LAMBDA
    )


def _expect(buf):
    tok = buf.pop()
    if tok is None:
        raise SyntaxError("Incomplete expression")
    return tok


def _expect_token(buf, expected):
    tok = _expect(buf)
    if tok != expected:
        raise SyntaxError(f"Expected '{expected}' but found '{tok}'")


def _parse(buf):
    tok = _expect(buf)

    if _is_number(tok):
        expr = Literal(tok)
    elif tok == KEYWORD_LAMBDA:
        params = []
        t = _expect(buf)
        if t != ":":
            while True:
                if not _is_identifier(t):
                    raise SyntaxError(f"'{t}' is not a valid parameter name")
                params.append(t)
                t = _expect(buf)
                if t == ":":
                    break
                if t != ",":
                    raise SyntaxError(f"Expected ',' or ':' but found '{t}'")
                t = _expect(buf)
        body = _parse(buf)
        return LambdaExpr(params, body)
    elif tok == "(":
        expr = _parse(buf)
        _expect_token(buf, ")")
    elif _is_identifier(tok):
        expr = Name(tok)
    else:
        raise SyntaxError(f"'{tok}' cannot start an expression")

    while buf.current() == "(":
        buf.pop()
        operands = []
        if buf.current() == ")":
            buf.pop()
        else:
            while True:
                operands.append(_parse(buf))
                t = _expect(buf)
                if t == ")":
                    break
                if t != ",":
                    raise SyntaxError(f"Expected ',' or ')' but found '{t}'")
        expr = CallExpr(expr, operands)

    return expr


def read(s):
    """Tokenize the string and parse exactly one expression from it."""
    tokens = tokenize(s)
    buf = Buffer(tokens)
    if not buf.has_more():
        raise SyntaxError("Incomplete expression")
    expr = _parse(buf)
    if buf.has_more():
        raise SyntaxError(f"Unexpected token '{buf.current()}'")
    return expr
