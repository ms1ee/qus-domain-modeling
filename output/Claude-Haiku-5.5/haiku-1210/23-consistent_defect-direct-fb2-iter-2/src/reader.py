"""Lexical analysis (tokenize) and syntax analysis (read) of PyCombinator code."""

import re

from .buffer import Buffer
from .expr import Literal, Name, CallExpr, LambdaExpr

DELIMITERS = frozenset("(),:")
KEYWORDS = frozenset({"lambda", "fn"})
NUMERAL_RE = re.compile(r"-?(?:[0-9]+\.?[0-9]*|\.[0-9]+)")


def tokenize(s):
    """Split a string into tokens.

    Numerals become Python numbers (int or float); every other token is a str.
    """
    tokens = []
    i, n = 0, len(s)
    while i < n:
        c = s[i]
        if c.isspace():
            i += 1
        elif c in DELIMITERS:
            tokens.append(c)
            i += 1
        elif c.isalpha() or c == "_":
            j = i + 1
            while j < n and (s[j].isalnum() or s[j] == "_"):
                j += 1
            tokens.append(s[i:j])
            i = j
        elif c.isdigit() or c == "." or c == "-":
            j = i + 1
            if c == "-":
                if not (j < n and (s[j].isdigit() or s[j] == ".")):
                    raise SyntaxError(f"'{c}' is not a token")
            while j < n and (s[j].isalnum() or s[j] in "_."):
                j += 1
            text = s[i:j]
            if not NUMERAL_RE.fullmatch(text):
                raise SyntaxError(f"'{text}' is not a numeral")
            tokens.append(float(text) if "." in text else int(text))
            i = j
        else:
            raise SyntaxError(f"'{c}' is not a token")
    return tokens


def next_token(src):
    """Consume and return the next token of the buffer.

    Raises SyntaxError("Incomplete expression") if no tokens remain.
    """
    if not src.has_more():
        raise SyntaxError("Incomplete expression")
    return src.pop()


def _is_name(tok):
    return (
        isinstance(tok, str)
        and tok not in DELIMITERS
        and tok not in KEYWORDS
        and tok.isidentifier()
    )


def _is_numeral(tok):
    return isinstance(tok, (int, float)) and not isinstance(tok, bool)


def _unexpected(tok):
    return SyntaxError(f"Unexpected token '{tok}'")


def _parse_expr(src):
    tok = next_token(src)
    if tok in KEYWORDS and isinstance(tok, str):
        expr = _parse_lambda(src)
    elif _is_numeral(tok):
        expr = Literal(tok)
    elif tok == "(":
        expr = _parse_expr(src)
        closing = next_token(src)
        if closing != ")":
            raise _unexpected(closing)
    elif _is_name(tok):
        expr = Name(tok)
    else:
        raise _unexpected(tok)

    # Call postfix: operator followed by a parenthesized argument list.
    while src.has_more() and src.current() == "(":
        next_token(src)
        operands = _parse_args(src)
        expr = CallExpr(expr, operands)
    return expr


def _parse_args(src):
    operands = []
    if src.has_more() and src.current() == ")":
        next_token(src)
        return operands
    while True:
        operands.append(_parse_expr(src))
        tok = next_token(src)
        if tok == ")":
            return operands
        if tok != ",":
            raise _unexpected(tok)


def _parse_lambda(src):
    parameters = []
    if src.has_more() and src.current() == ":":
        next_token(src)
    else:
        while True:
            tok = next_token(src)
            if not _is_name(tok):
                raise _unexpected(tok)
            parameters.append(tok)
            tok = next_token(src)
            if tok == ":":
                break
            if tok != ",":
                raise _unexpected(tok)
    body = _parse_expr(src)
    return LambdaExpr(parameters, body)


def read(s):
    """Tokenize the string and parse exactly one expression from it."""
    src = Buffer(tokenize(s))
    expr = _parse_expr(src)
    if src.has_more():
        raise _unexpected(src.current())
    return expr
