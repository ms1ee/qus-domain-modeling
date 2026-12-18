"""Lexical and syntactic analysis for PyCombinator."""

import re

from src.buffer import Buffer
from src.expr import CallExpr, LambdaExpr, Literal, Name

DELIMITERS = {"(", ")", ",", ":"}
KEYWORDS = {"lambda"}
_NUMERAL_RE = re.compile(r"[+-]?([0-9]+\.?[0-9]*|\.[0-9]+)([eE][+-]?[0-9]+)?")
_OPERAND_START_CONTEXT = {"(", ",", ":", "lambda"}


def _parse_numeral(text):
    if not _NUMERAL_RE.fullmatch(text):
        raise SyntaxError("'%s' is not a numeral" % text)
    if "." in text or "e" in text or "E" in text:
        return float(text)
    return int(text)


def _scan_numeral(s, start):
    """Return the end index of the numeral run starting at `start`.

    A leading sign is part of the run; a sign inside the run is only
    accepted directly after an exponent marker.
    """
    n = len(s)
    j = start
    while j < n:
        ch = s[j]
        if ch in "+-" and j == start:
            j += 1
        elif ch in "+-" and j > start and s[j - 1] in "eE":
            j += 1
        elif ch.isalnum() or ch in "._":
            j += 1
        else:
            break
    return j


def _sign_allowed(tokens):
    """A leading sign is part of a numeral only where an operand is expected."""
    if not tokens:
        return True
    prev = tokens[-1]
    return isinstance(prev, str) and prev in _OPERAND_START_CONTEXT


def tokenize(s):
    """Split a string into tokens.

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
        elif c in "+-" and i + 1 < n and (
            ("0" <= s[i + 1] <= "9") or s[i + 1] == "."
        ) and _sign_allowed(tokens):
            j = _scan_numeral(s, i)
            tokens.append(_parse_numeral(s[i:j]))
            i = j
        elif ("0" <= c <= "9") or c == ".":
            j = _scan_numeral(s, i)
            tokens.append(_parse_numeral(s[i:j]))
            i = j
        elif c.isalpha() or c == "_":
            j = i
            while j < n and (s[j].isalnum() or s[j] == "_"):
                j += 1
            tokens.append(s[i:j])
            i = j
        else:
            raise SyntaxError("'%s' is not a token" % c)
    return tokens


def next_token(src: Buffer):
    """Consume and return the next token of the buffer."""
    if not src.has_more():
        raise SyntaxError("Incomplete expression")
    return src.pop()


def _is_number(tok):
    return isinstance(tok, (int, float)) and not isinstance(tok, bool)


def _is_name(tok):
    return (
        isinstance(tok, str)
        and len(tok) > 0
        and (tok[0].isalpha() or tok[0] == "_")
        and tok not in KEYWORDS
    )


def _expect_name(src):
    tok = src.current()
    if tok is None:
        raise SyntaxError("Incomplete expression")
    if not _is_name(tok):
        raise SyntaxError("Unexpected token '%s', expected a parameter name" % tok)
    return next_token(src)


def _expect(src, symbol):
    tok = src.current()
    if tok is None:
        raise SyntaxError("Incomplete expression")
    if tok != symbol:
        raise SyntaxError("Expected '%s' but got '%s'" % (symbol, tok))
    return next_token(src)


def _parse_expr(src):
    tok = src.current()
    if tok is None:
        raise SyntaxError("Incomplete expression")
    if tok == "lambda":
        return _parse_lambda(src)
    return _parse_call(src)


def _parse_lambda(src):
    _expect(src, "lambda")
    params = []
    tok = src.current()
    if tok != ":":
        while True:
            params.append(_expect_name(src))
            if src.current() == ",":
                next_token(src)
                continue
            break
    _expect(src, ":")
    body = _parse_expr(src)
    return LambdaExpr(params, body)


def _parse_call(src):
    expr = _parse_atom(src)
    while src.current() == "(":
        next_token(src)
        args = []
        if src.current() != ")":
            while True:
                args.append(_parse_expr(src))
                if src.current() == ",":
                    next_token(src)
                    continue
                break
        _expect(src, ")")
        expr = CallExpr(expr, args)
    return expr


def _parse_atom(src):
    tok = src.current()
    if tok is None:
        raise SyntaxError("Incomplete expression")
    if _is_number(tok):
        next_token(src)
        return Literal(tok)
    if tok == "(":
        next_token(src)
        expr = _parse_expr(src)
        _expect(src, ")")
        return expr
    if _is_name(tok):
        return Name(next_token(src))
    raise SyntaxError("Unexpected token '%s'" % tok)


def read(s: str):
    """Tokenize the string and parse exactly one expression."""
    src = Buffer(tokenize(s))
    if not src.has_more():
        raise SyntaxError("Incomplete expression")
    expr = _parse_expr(src)
    if src.has_more():
        raise SyntaxError("Unexpected token '%s' after expression" % src.current())
    return expr
