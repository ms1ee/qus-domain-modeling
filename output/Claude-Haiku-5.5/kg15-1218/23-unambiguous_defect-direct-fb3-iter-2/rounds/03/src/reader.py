"""Lexical and syntactic analysis for PyCombinator."""

import string

from src.buffer import Buffer
from src.expr import Literal, Name, CallExpr, LambdaExpr

DELIMITERS = ("(", ")", ",", ":")
KEYWORDS = ("lambda",)

# Tokens after which a leading '+' or '-' starts a signed numeral.
_SIGN_PREFIX = ("(", ",", ":")

_DIGITS = "0123456789"
_LETTERS = string.ascii_letters + "_"
_ALNUM = _LETTERS + _DIGITS


def _to_numeral(text):
    """Convert numeral text to a Python int or float.

    Supports decimal integers, integers with 0x/0o/0b prefixes, and
    floating-point numbers (including exponent notation).
    """
    # Base 0 handles 0x / 0o / 0b prefixes; it rejects leading-zero decimals,
    # which are then parsed as plain decimal integers.
    for base in (0, 10):
        try:
            return int(text, base)
        except ValueError:
            pass
    try:
        return float(text)
    except ValueError:
        raise SyntaxError(f"'{text}' is not a numeral")


def tokenize(s):
    """Split a string into tokens.

    Numerals become Python numbers; every other token is a str.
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

        is_sign = (
            c in "+-"
            and i + 1 < n
            and (
                s[i + 1] in _DIGITS
                or (s[i + 1] == "." and i + 2 < n and s[i + 2] in _DIGITS)
            )
            and (not tokens or tokens[-1] in _SIGN_PREFIX)
        )
        if is_sign or c in _DIGITS or (c == "." and i + 1 < n and s[i + 1] in _DIGITS):
            start = i
            if c in "+-":
                i += 1
                c = s[i]
            j = i + 1
            while j < n:
                ch = s[j]
                if ch in _ALNUM or ch == ".":
                    j += 1
                elif ch in "+-" and s[j - 1] in "eE":
                    j += 1
                else:
                    break
            tokens.append(_to_numeral(s[start:j]))
            i = j
            continue
        if c in _LETTERS:
            j = i + 1
            while j < n and s[j] in _ALNUM:
                j += 1
            tokens.append(s[i:j])
            i = j
            continue
        raise SyntaxError(f"'{c}' is not a token")
    return tokens


def next_token(src: Buffer):
    """Consume and return the next token from the buffer.

    Raises SyntaxError("Incomplete expression") if no tokens remain.
    """
    if not src.has_more():
        raise SyntaxError("Incomplete expression")
    return src.pop()


def _is_identifier(tok):
    return isinstance(tok, str) and tok.isidentifier() and tok not in KEYWORDS


def _parse_lambda(src: Buffer):
    """Parse the remainder of a lambda expression after the 'lambda' keyword."""
    params = []
    if src.current() != ":":
        while True:
            tok = next_token(src)
            if not _is_identifier(tok):
                raise SyntaxError(
                    f"Unexpected token '{tok}', expected a parameter name"
                )
            if tok in params:
                raise SyntaxError(f"Duplicate parameter name '{tok}'")
            params.append(tok)
            if src.current() == ",":
                src.pop()
                continue
            break
    tok = next_token(src)
    if tok != ":":
        raise SyntaxError(f"Unexpected token '{tok}', expected ':'")
    body = _parse(src)
    return LambdaExpr(params, body)


def _parse(src: Buffer):
    """Parse one expression from the buffer."""
    tok = next_token(src)

    if not isinstance(tok, str):
        base = Literal(tok)
    elif tok == "lambda":
        return _parse_lambda(src)
    elif tok == "(":
        inner = _parse(src)
        close = next_token(src)
        if close != ")":
            raise SyntaxError(f"Unexpected token '{close}', expected ')'")
        base = inner
    elif _is_identifier(tok):
        base = Name(tok)
    else:
        raise SyntaxError(f"Unexpected token '{tok}'")

    # Postfix call expressions: operator(arg, ...), possibly repeated.
    while src.current() == "(":
        src.pop()
        operands = []
        if src.current() == ")":
            src.pop()
        else:
            while True:
                operands.append(_parse(src))
                sep = next_token(src)
                if sep == ")":
                    break
                if sep != ",":
                    raise SyntaxError(
                        f"Unexpected token '{sep}', expected ',' or ')'"
                    )
        base = CallExpr(base, operands)
    return base


def read(s: str):
    """Tokenize the string and parse exactly one expression from it."""
    src = Buffer(tokenize(s))
    expr = _parse(src)
    if src.has_more():
        raise SyntaxError(f"Unexpected token '{src.current()}'")
    return expr
