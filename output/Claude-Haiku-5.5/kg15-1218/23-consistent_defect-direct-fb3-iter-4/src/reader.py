"""Lexical analysis (tokenize) and syntax analysis (parse) for PyCombinator."""

import re

from src.buffer import Buffer
from src.expr import Literal, Name, CallExpr, LambdaExpr

DIGITS = "0123456789"
DELIMITERS = "(),:"
KEYWORD_LAMBDA = "lambda"
NUMERAL_PATTERN = re.compile(r"-?[0-9]+(?:\.[0-9]+)?")


def _is_word_char(ch):
    return ch.isascii() and (ch.isalnum() or ch == "_")


def next_token(src):
    """Read one token from the character Buffer `src`.

    Returns the token (a Python number for numerals, a str otherwise),
    or None when the input is exhausted.
    """
    while src.has_more() and src.current().isspace():
        src.pop()
    if not src.has_more():
        return None

    ch = src.current()

    # Delimiters
    if ch in DELIMITERS:
        src.pop()
        return ch

    # Numerals (possibly negative, possibly decimal)
    nxt = src.peek()
    if ch in DIGITS or (ch == "-" and nxt is not None and nxt in DIGITS):
        chars = []
        if ch == "-":
            chars.append(src.pop())
        while src.has_more() and _is_word_char(src.current()) or (
            src.has_more() and src.current() == "."
        ):
            chars.append(src.pop())
        text = "".join(chars)
        if not NUMERAL_PATTERN.fullmatch(text):
            raise SyntaxError(f"'{text}' is not a numeral")
        if "." in text:
            return float(text)
        return int(text)

    # Identifiers and keywords
    if ch == "_" or (ch.isascii() and ch.isalpha()):
        chars = []
        while src.has_more() and _is_word_char(src.current()):
            chars.append(src.pop())
        return "".join(chars)

    src.pop()
    raise SyntaxError(f"'{ch}' is not a token")


def tokenize(s):
    """Convert the string `s` into a list of tokens."""
    src = Buffer(s)
    tokens = []
    while True:
        token = next_token(src)
        if token is None:
            break
        tokens.append(token)
    return tokens


def _is_number(token):
    return isinstance(token, (int, float))


def _is_name(token):
    return (
        isinstance(token, str)
        and token != KEYWORD_LAMBDA
        and len(token) > 0
        and (token[0] == "_" or (token[0].isascii() and token[0].isalpha()))
    )


def _expect(buf, symbol):
    tok = buf.current()
    if tok is None:
        raise SyntaxError("Incomplete expression")
    if tok != symbol:
        raise SyntaxError(f"'{tok}' is not expected here, expected '{symbol}'")
    buf.pop()


def _parse_args(buf):
    """Parse call arguments after an opening parenthesis has been consumed."""
    args = []
    if buf.current() is None:
        raise SyntaxError("Incomplete expression")
    if buf.current() == ")":
        buf.pop()
        return args
    while True:
        args.append(_parse_expr(buf))
        tok = buf.current()
        if tok is None:
            raise SyntaxError("Incomplete expression")
        if tok == ",":
            buf.pop()
            if buf.current() == ")":
                buf.pop()
                return args
            continue
        if tok == ")":
            buf.pop()
            return args
        raise SyntaxError(f"'{tok}' is not expected here")


def _parse_lambda(buf):
    """Parse a lambda expression after the `lambda` keyword has been consumed."""
    params = []
    if buf.current() is None:
        raise SyntaxError("Incomplete expression")
    if buf.current() != ":":
        while True:
            tok = buf.current()
            if tok is None:
                raise SyntaxError("Incomplete expression")
            if not _is_name(tok):
                raise SyntaxError(f"'{tok}' is not a parameter name")
            buf.pop()
            params.append(tok)
            if buf.current() == ",":
                buf.pop()
                continue
            break
    _expect(buf, ":")
    body = _parse_expr(buf)
    return LambdaExpr(params, body)


def _parse_primary(buf):
    tok = buf.current()
    if tok is None:
        raise SyntaxError("Incomplete expression")
    if _is_number(tok):
        buf.pop()
        return Literal(tok)
    if tok == "(":
        buf.pop()
        expr = _parse_expr(buf)
        _expect(buf, ")")
        return expr
    if tok == KEYWORD_LAMBDA:
        buf.pop()
        return _parse_lambda(buf)
    if _is_name(tok):
        buf.pop()
        return Name(tok)
    raise SyntaxError(f"'{tok}' is not expected here")


def _parse_expr(buf):
    expr = _parse_primary(buf)
    # Postfix call expressions: expr(arg, ...)
    while buf.current() == "(":
        buf.pop()
        operands = _parse_args(buf)
        expr = CallExpr(expr, operands)
    return expr


def read(s):
    """Tokenize the string `s` and parse exactly one expression from it."""
    buf = Buffer(tokenize(s))
    if not buf.has_more():
        raise SyntaxError("Incomplete expression")
    expr = _parse_expr(buf)
    if buf.has_more():
        raise SyntaxError(f"'{buf.current()}' is not expected here")
    return expr
