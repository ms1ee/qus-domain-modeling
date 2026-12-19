"""Lexical and syntactic analysis for PyCombinator.

Tokens are represented as Python values: numerals become int or float,
every other token becomes a str. Numerals may carry a leading minus sign.
"""

import re

from src.buffer import Buffer
from src.expr import Literal, Name, CallExpr, LambdaExpr

DELIMITERS = "(),:"
KEYWORDS = {"lambda"}

_NUMERAL_RE = re.compile(r"(?:[0-9]+\.?[0-9]*|\.[0-9]+)(?:[eE][+-]?[0-9]+)?")


def _is_digit(c):
    return "0" <= c <= "9"


def _is_letter(c):
    return ("a" <= c <= "z") or ("A" <= c <= "Z") or c == "_"


def _is_alnum(c):
    return _is_letter(c) or _is_digit(c)


def _parse_numeral(text):
    """Convert numeral text (optionally signed) to int or float, or raise SyntaxError."""
    negative = text.startswith("-")
    body = text[1:] if negative else text
    if not _NUMERAL_RE.fullmatch(body):
        raise SyntaxError(f"'{text}' is not a numeral")
    if any(ch in body for ch in ".eE"):
        value = float(body)
    else:
        value = int(body)
    return -value if negative else value


def tokenize(s):
    """Split the string s into a list of tokens."""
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
        elif c == "-" or _is_digit(c) or c == ".":
            sign_len = 1 if c == "-" else 0
            k = i + sign_len
            if k < n and (_is_digit(s[k]) or (s[k] == "." and k + 1 < n and _is_digit(s[k + 1]))):
                j = k + 1
                while j < n:
                    ch = s[j]
                    if _is_alnum(ch) or ch == ".":
                        j += 1
                    elif ch in "+-" and s[j - 1] in "eE":
                        j += 1
                    else:
                        break
                tokens.append(_parse_numeral(s[i:j]))
                i = j
            elif c == "-":
                raise SyntaxError("'-' is not a token")
            else:
                raise SyntaxError(f"'{c}' is not a token")
        elif _is_letter(c):
            j = i + 1
            while j < n and _is_alnum(s[j]):
                j += 1
            tokens.append(s[i:j])
            i = j
        else:
            raise SyntaxError(f"'{c}' is not a token")
    return tokens


def next_token(src: Buffer):
    """Consume and return the next token; raise if the input has ended."""
    if src.current() is None:
        raise SyntaxError("Incomplete expression")
    return src.pop()


def _peek(src):
    return src.current()


def _is_number(tok):
    return isinstance(tok, (int, float)) and not isinstance(tok, bool)


def _is_name(tok):
    return (
        isinstance(tok, str)
        and len(tok) > 0
        and _is_letter(tok[0])
        and tok not in KEYWORDS
    )


def _expect(src, expected):
    tok = next_token(src)
    if tok != expected:
        raise SyntaxError(f"Unexpected token '{tok}', expected '{expected}'")


def _read_param(src):
    tok = next_token(src)
    if not _is_name(tok):
        raise SyntaxError(f"Unexpected token '{tok}' in parameter list")
    return tok


def _read_atom(src):
    tok = next_token(src)
    if _is_number(tok):
        return Literal(tok)
    if tok == "(":
        expr = _read_expr(src)
        _expect(src, ")")
        return expr
    if tok == "lambda":
        params = []
        if _peek(src) != ":":
            params.append(_read_param(src))
            while _peek(src) == ",":
                src.pop()
                params.append(_read_param(src))
        _expect(src, ":")
        body = _read_expr(src)
        return LambdaExpr(params, body)
    if _is_name(tok):
        return Name(tok)
    raise SyntaxError(f"Unexpected token '{tok}'")


def _read_expr(src):
    expr = _read_atom(src)
    while _peek(src) == "(":
        src.pop()
        operands = []
        if _peek(src) != ")":
            operands.append(_read_expr(src))
            while _peek(src) == ",":
                src.pop()
                operands.append(_read_expr(src))
        _expect(src, ")")
        expr = CallExpr(expr, operands)
    return expr


def read(s: str):
    """Tokenize s and parse exactly one expression from it."""
    src = Buffer(tokenize(s))
    expr = _read_expr(src)
    if src.has_more():
        raise SyntaxError(f"Unexpected token '{src.current()}'")
    return expr
