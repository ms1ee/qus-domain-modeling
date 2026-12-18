"""Lexer and parser for PyCombinator."""

import re
import string

from src.buffer import Buffer
from src.expr import Literal, Name, CallExpr, LambdaExpr

DELIMITERS = ("(", ")", ",", ":")
KEYWORDS = ("lambda",)

_DIGITS = "0123456789"
_IDENT_START = string.ascii_letters + "_"
_IDENT_PART = _IDENT_START + _DIGITS
_NUMERAL_CHARS = _IDENT_PART + "."
_NUMERAL_RE = re.compile(r"-?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)")


# ---------------------------------------------------------------- lexer

def _is_digit(ch):
    return ch is not None and ch in _DIGITS


def _starts_numeral(src):
    ch = src.peek(0)
    if _is_digit(ch):
        return True
    if ch == ".":
        return _is_digit(src.peek(1))
    if ch == "-":
        nxt = src.peek(1)
        return _is_digit(nxt) or (nxt == "." and _is_digit(src.peek(2)))
    return False


def _read_numeral(src):
    chars = []
    if src.current() == "-":
        chars.append(src.pop())
    while src.current() is not None and src.current() in _NUMERAL_CHARS:
        chars.append(src.pop())
    text = "".join(chars)
    if not _NUMERAL_RE.fullmatch(text):
        raise SyntaxError(f"'{text}' is not a numeral")
    if "." in text:
        return float(text)
    return int(text)


def _read_identifier(src):
    chars = []
    while src.current() is not None and src.current() in _IDENT_PART:
        chars.append(src.pop())
    return "".join(chars)


def next_token(src):
    """Read the next token from a Buffer.

    Returns None when the input is exhausted. Numerals are returned as Python
    numbers; every other token is returned as a str.
    """
    src.skip_whitespace()
    ch = src.current()
    if ch is None:
        return None
    if ch in DELIMITERS:
        src.pop()
        return ch
    if _starts_numeral(src):
        return _read_numeral(src)
    if ch in _IDENT_START:
        return _read_identifier(src)
    raise SyntaxError(f"'{ch}' is not a token")


def tokenize(s):
    """Convert a string into a list of tokens."""
    src = Buffer(s)
    tokens = []
    while True:
        token = next_token(src)
        if token is None:
            break
        tokens.append(token)
    return tokens


# ---------------------------------------------------------------- parser

def _is_number(tok):
    return isinstance(tok, (int, float)) and not isinstance(tok, bool)


def _is_op(tok, text):
    return isinstance(tok, str) and tok == text


def _is_identifier(tok):
    return isinstance(tok, str) and tok not in DELIMITERS and tok not in KEYWORDS


def _unexpected(tok):
    return SyntaxError(f"Unexpected token '{tok}'")


def _parse(tokens, i):
    """Parse an expression starting at index i. Returns (Expr, next_index)."""
    expr, i = _parse_primary(tokens, i)
    while i < len(tokens) and _is_op(tokens[i], "("):
        i += 1
        args = []
        if i < len(tokens) and _is_op(tokens[i], ")"):
            i += 1
        else:
            while True:
                arg, i = _parse(tokens, i)
                args.append(arg)
                if i >= len(tokens):
                    raise SyntaxError("Incomplete expression")
                tok = tokens[i]
                if _is_op(tok, ")"):
                    i += 1
                    break
                if _is_op(tok, ","):
                    i += 1
                    continue
                raise _unexpected(tok)
        expr = CallExpr(expr, args)
    return expr, i


def _parse_primary(tokens, i):
    if i >= len(tokens):
        raise SyntaxError("Incomplete expression")
    tok = tokens[i]
    if _is_number(tok):
        return Literal(tok), i + 1
    if _is_op(tok, "lambda"):
        return _parse_lambda(tokens, i + 1)
    if _is_op(tok, "("):
        expr, i = _parse(tokens, i + 1)
        if i >= len(tokens):
            raise SyntaxError("Incomplete expression")
        if not _is_op(tokens[i], ")"):
            raise _unexpected(tokens[i])
        return expr, i + 1
    if _is_identifier(tok):
        return Name(tok), i + 1
    raise _unexpected(tok)


def _parse_lambda(tokens, i):
    params = []
    if not (i < len(tokens) and _is_op(tokens[i], ":")):
        while True:
            if i >= len(tokens):
                raise SyntaxError("Incomplete expression")
            tok = tokens[i]
            if not _is_identifier(tok):
                raise _unexpected(tok)
            params.append(tok)
            i += 1
            if i >= len(tokens):
                raise SyntaxError("Incomplete expression")
            if _is_op(tokens[i], ","):
                i += 1
                continue
            break
    if i >= len(tokens):
        raise SyntaxError("Incomplete expression")
    if not _is_op(tokens[i], ":"):
        raise _unexpected(tokens[i])
    body, i = _parse(tokens, i + 1)
    return LambdaExpr(params, body), i


def read(s):
    """Tokenize a string and parse exactly one expression from it."""
    tokens = tokenize(s)
    expr, index = _parse(tokens, 0)
    if index < len(tokens):
        raise _unexpected(tokens[index])
    return expr
