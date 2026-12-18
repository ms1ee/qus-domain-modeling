"""Lexical analysis and syntax analysis for PyCombinator."""

import re

from src.buffer import Buffer
from src.expr import Literal, Name, CallExpr, LambdaExpr

DELIMITERS = ("(", ")", ",", ":")
KEYWORDS = ("lambda",)

_NUMERAL_RE = re.compile(r"[0-9]+(?:\.[0-9]+)?")


def _is_digit(c):
    return "0" <= c <= "9"


def _is_word_start(c):
    return c == "_" or (c.isascii() and c.isalpha())


def _is_word_char(c):
    return c == "_" or (c.isascii() and c.isalnum())


def next_token(src):
    """Read the next token from a character Buffer.

    Whitespace is skipped. Returns the token as a Python number for numerals,
    or as a str for delimiters, keywords and identifiers. Returns None when the
    character buffer is exhausted.
    """
    while src.has_more() and src.current().isspace():
        src.pop()
    if not src.has_more():
        return None

    c = src.current()

    if c in DELIMITERS:
        src.pop()
        return c

    if _is_digit(c):
        chars = []
        while src.has_more() and (_is_word_char(src.current()) or src.current() == "."):
            chars.append(src.pop())
        text = "".join(chars)
        if not _NUMERAL_RE.fullmatch(text):
            raise SyntaxError(f"'{text}' is not a numeral")
        if "." in text:
            return float(text)
        return int(text)

    if _is_word_start(c):
        chars = []
        while src.has_more() and _is_word_char(src.current()):
            chars.append(src.pop())
        return "".join(chars)

    raise SyntaxError(f"'{c}' is not a token")


def tokenize(s):
    """Convert a source string into a list of tokens."""
    src = Buffer(s)
    tokens = []
    while True:
        token = next_token(src)
        if token is None:
            break
        tokens.append(token)
    return tokens


# ---------------------------------------------------------------------------
# Parser helpers
# ---------------------------------------------------------------------------

def _take(src):
    """Consume the next token of a token Buffer, failing if none is left."""
    if not src.has_more():
        raise SyntaxError("Incomplete expression")
    return src.pop()


def _is_number(tok):
    return isinstance(tok, (int, float)) and not isinstance(tok, bool)


def _is_name(tok):
    return isinstance(tok, str) and tok not in DELIMITERS and tok not in KEYWORDS


def _unexpected(tok):
    return SyntaxError(f"Unexpected token '{tok}'")


def read(s):
    """Tokenize the string and parse exactly one expression from it."""
    src = Buffer(tokenize(s))
    expr = _read_expr(src)
    if src.has_more():
        raise _unexpected(src.current())
    return expr


def _read_expr(src):
    """expr := primary ( '(' [expr (',' expr)*] ')' )*"""
    expr = _read_primary(src)
    while src.has_more() and src.current() == "(":
        src.pop()
        operands = _read_arguments(src)
        expr = CallExpr(expr, operands)
    return expr


def _read_arguments(src):
    """Read call arguments after the opening parenthesis, including the closing one."""
    operands = []
    if src.has_more() and src.current() == ")":
        src.pop()
        return operands
    while True:
        operands.append(_read_expr(src))
        tok = _take(src)
        if tok == ")":
            return operands
        if tok != ",":
            raise _unexpected(tok)


def _read_primary(src):
    """primary := NUMBER | NAME | '(' expr ')' | lambda_expr"""
    tok = _take(src)
    if _is_number(tok):
        return Literal(tok)
    if tok == "lambda":
        return _read_lambda(src)
    if tok == "(":
        expr = _read_expr(src)
        closing = _take(src)
        if closing != ")":
            raise _unexpected(closing)
        return expr
    if _is_name(tok):
        return Name(tok)
    raise _unexpected(tok)


def _read_lambda(src):
    """lambda_expr := 'lambda' [NAME (',' NAME)*] ':' expr"""
    params = []
    if src.has_more() and src.current() == ":":
        src.pop()
    else:
        while True:
            name = _take(src)
            if not _is_name(name):
                raise _unexpected(name)
            if name in params:
                raise SyntaxError(f"Duplicate parameter '{name}'")
            params.append(name)
            sep = _take(src)
            if sep == ":":
                break
            if sep != ",":
                raise _unexpected(sep)
    body = _read_expr(src)
    return LambdaExpr(params, body)
