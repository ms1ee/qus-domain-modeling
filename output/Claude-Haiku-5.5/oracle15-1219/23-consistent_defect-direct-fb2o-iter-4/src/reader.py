"""Lexical analysis (tokenize) and syntax analysis (parse) for PyCombinator."""

import re

from .buffer import Buffer
from .expr import CallExpr, LambdaExpr, Literal, Name

DELIMITERS = "(),:"
NUMERAL_RE = re.compile(r"-?\d+(\.\d+)?")


def _is_ident_start(c):
    return c == "_" or ("a" <= c <= "z") or ("A" <= c <= "Z")


def _is_ident_char(c):
    return _is_ident_start(c) or ("0" <= c <= "9")


def tokenize(s):
    """Split a string into tokens.

    Numeral tokens are returned as Python numbers (int or float); every other
    token is returned as a str.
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
        if _is_ident_start(c):
            j = i + 1
            while j < n and _is_ident_char(s[j]):
                j += 1
            tokens.append(s[i:j])
            i = j
            continue
        if ("0" <= c <= "9") or c in "-.":
            j = i + 1
            while j < n and (_is_ident_char(s[j]) or s[j] in ".-"):
                j += 1
            text = s[i:j]
            if not NUMERAL_RE.fullmatch(text):
                raise SyntaxError(f"'{text}' is not a numeral")
            tokens.append(float(text) if "." in text else int(text))
            i = j
            continue
        raise SyntaxError(f"'{c}' is not a token")
    return tokens


def next_token(src: Buffer):
    """Consume and return the next token from the buffer."""
    if not src.has_more():
        raise SyntaxError("Incomplete expression")
    return src.pop()


def _is_number(tok):
    return isinstance(tok, (int, float)) and not isinstance(tok, bool)


def _is_name(tok):
    return (
        isinstance(tok, str)
        and tok != "lambda"
        and tok not in DELIMITERS
        and len(tok) > 0
        and _is_ident_start(tok[0])
    )


def _expect(src, delimiter):
    tok = next_token(src)
    if tok != delimiter:
        raise SyntaxError(f"Unexpected token '{tok}', expected '{delimiter}'")


def _parse_lambda(src):
    params = []
    if not (src.has_more() and src.current() == ":"):
        while True:
            tok = next_token(src)
            if not _is_name(tok):
                raise SyntaxError(f"Unexpected token '{tok}' in lambda parameter list")
            params.append(tok)
            if src.has_more() and src.current() == ",":
                src.pop()
                continue
            break
    _expect(src, ":")
    body = _parse_expr(src)
    return LambdaExpr(params, body)


def _parse_expr(src):
    tok = next_token(src)
    if _is_number(tok):
        expr = Literal(tok)
    elif tok == "(":
        expr = _parse_expr(src)
        _expect(src, ")")
    elif tok == "lambda":
        expr = _parse_lambda(src)
    elif _is_name(tok):
        expr = Name(tok)
    else:
        raise SyntaxError(f"Unexpected token '{tok}'")

    # Call expressions: operator followed by one or more parenthesized groups.
    while src.has_more() and src.current() == "(":
        src.pop()
        operands = []
        if src.has_more() and src.current() == ")":
            src.pop()
        else:
            while True:
                operands.append(_parse_expr(src))
                sep = next_token(src)
                if sep == ")":
                    break
                if sep != ",":
                    raise SyntaxError(f"Unexpected token '{sep}' in argument list")
        expr = CallExpr(expr, operands)
    return expr


def read(s: str):
    """Tokenize the string and parse exactly one expression from it."""
    tokens = tokenize(s)
    if not tokens:
        raise SyntaxError("Incomplete expression")
    src = Buffer(tokens)
    expr = _parse_expr(src)
    if src.has_more():
        raise SyntaxError(f"Unexpected token '{src.current()}' after expression")
    return expr
