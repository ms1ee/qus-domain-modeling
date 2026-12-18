"""Lexer and parser for PyCombinator."""

import re
import string

from .buffer import Buffer
from .expr import Literal, Name, CallExpr, LambdaExpr


DELIMITERS = ("(", ")", ",", ":")
KEYWORDS = ("lambda",)
DIGITS = "0123456789"
IDENT_START = string.ascii_letters + "_"
IDENT_CHARS = string.ascii_letters + string.digits + "_"
NUMERAL_RE = re.compile(r"[0-9]+(\.[0-9]*)?|\.[0-9]+")


def _is_identifier(token):
    if not isinstance(token, str) or not token:
        return False
    if token in KEYWORDS:
        return False
    if token[0] not in IDENT_START:
        return False
    return all(ch in IDENT_CHARS for ch in token)


def _make_numeral(text):
    if NUMERAL_RE.fullmatch(text) is None:
        raise SyntaxError(f"'{text}' is not a numeral")
    if "." in text:
        return float(text)
    return int(text)


def tokenize(s):
    """Convert a string into a list of tokens.

    Numeral tokens are Python numbers; every other token is a str.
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
        elif c in DIGITS or (c == "." and i + 1 < n and s[i + 1] in DIGITS):
            j = i
            while j < n and (s[j] in DIGITS or s[j] == "."):
                j += 1
            while j < n and s[j] in IDENT_CHARS:
                j += 1
            tokens.append(_make_numeral(s[i:j]))
            i = j
        elif c in IDENT_START:
            j = i + 1
            while j < n and s[j] in IDENT_CHARS:
                j += 1
            tokens.append(s[i:j])
            i = j
        else:
            raise SyntaxError(f"'{c}' is not a token")
    return tokens


def next_token(src):
    """Parse one expression from the token buffer src."""
    tok = src.pop()

    if not isinstance(tok, str):
        expr = Literal(tok)
    elif tok == "lambda":
        params = []
        if src.current() == ":":
            src.pop()
        else:
            while True:
                param = src.pop()
                if not _is_identifier(param):
                    raise SyntaxError(f"'{param}' is not a parameter name")
                params.append(param)
                sep = src.pop()
                if sep == ":":
                    break
                if sep != ",":
                    raise SyntaxError(f"'{sep}' is unexpected in lambda parameter list")
        body = next_token(src)
        expr = LambdaExpr(params, body)
    elif tok == "(":
        expr = next_token(src)
        closing = src.pop()
        if closing != ")":
            raise SyntaxError(f"Expected ')' but found '{closing}'")
    elif _is_identifier(tok):
        expr = Name(tok)
    else:
        raise SyntaxError(f"Unexpected token '{tok}'")

    while src.current() == "(":
        src.pop()
        args = []
        if src.current() == ")":
            src.pop()
        else:
            while True:
                args.append(next_token(src))
                sep = src.pop()
                if sep == ",":
                    continue
                if sep == ")":
                    break
                raise SyntaxError(f"Unexpected token '{sep}' in argument list")
        expr = CallExpr(expr, args)

    return expr


def read(s):
    """Tokenize the string and parse exactly one expression from it."""
    src = Buffer(tokenize(s))
    expr = next_token(src)
    if src.has_more():
        raise SyntaxError(f"Unexpected token '{src.current()}' after expression")
    return expr
