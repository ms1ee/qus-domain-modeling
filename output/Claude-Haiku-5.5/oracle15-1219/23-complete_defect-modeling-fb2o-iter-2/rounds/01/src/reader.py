"""Lexical analysis and syntax analysis for PyCombinator."""

import re

from src.buffer import Buffer
from src.expr import Literal, Name, CallExpr, LambdaExpr

_NUMERAL_RE = re.compile(
    r"[+-]?(?:[0-9]+(?:\.[0-9]*)?(?:[eE][+-]?[0-9]+)?|\.[0-9]+(?:[eE][+-]?[0-9]+)?)"
)
_IDENT_RE = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")
_DELIMITERS = "(),:"
_KEYWORDS = {"lambda"}


def _is_word_char(c):
    return c.isascii() and (c.isalnum() or c == "_")


def _operand_expected(tokens):
    """True if the next token must start an operand (sign may prefix a numeral)."""
    if not tokens:
        return True
    last = tokens[-1]
    return isinstance(last, str) and last in ("(", ",", ":")


def tokenize(s):
    """Convert a string into a list of tokens.

    Numeral tokens are returned as Python numbers (int or float); every other
    token (delimiters, keywords and identifiers) is returned as a str.
    """
    tokens = []
    i = 0
    n = len(s)
    while i < n:
        c = s[i]
        if c.isspace():
            i += 1
        elif c in _DELIMITERS:
            tokens.append(c)
            i += 1
        elif c.isascii() and (
            c.isdigit()
            or c == "."
            or (
                c in "+-"
                and i + 1 < n
                and s[i + 1].isascii()
                and (s[i + 1].isdigit() or s[i + 1] == ".")
                and _operand_expected(tokens)
            )
        ):
            start = i
            j = i + 1
            while j < n:
                d = s[j]
                if _is_word_char(d) or d == ".":
                    j += 1
                elif d in "+-" and s[j - 1] in "eE":
                    j += 1
                else:
                    break
            text = s[start:j]
            if not _NUMERAL_RE.fullmatch(text):
                raise SyntaxError(f"'{text}' is not a numeral")
            if any(ch in text for ch in ".eE"):
                tokens.append(float(text))
            else:
                tokens.append(int(text))
            i = j
        elif c.isascii() and (c.isalpha() or c == "_"):
            j = i + 1
            while j < n and _is_word_char(s[j]):
                j += 1
            tokens.append(s[i:j])
            i = j
        else:
            raise SyntaxError(f"'{c}' is not a token")
    return tokens


def _is_identifier(token):
    return (
        isinstance(token, str)
        and token not in _DELIMITERS
        and token not in _KEYWORDS
        and _IDENT_RE.fullmatch(token) is not None
    )


def _unexpected(token):
    return SyntaxError(f"Unexpected token '{token}'")


def next_token(src: Buffer):
    """Consume and return the next token of the buffer.

    Raises SyntaxError("Incomplete expression") if no tokens remain.
    """
    if not src.has_more():
        raise SyntaxError("Incomplete expression")
    return src.pop()


def _read_operands(src):
    """Read call operands; the opening '(' has already been consumed."""
    operands = []
    if src.has_more() and src.current() == ")":
        src.pop()
        return operands
    while True:
        operands.append(_read_expr(src))
        token = next_token(src)
        if isinstance(token, str) and token == ")":
            return operands
        if not (isinstance(token, str) and token == ","):
            raise _unexpected(token)


def _read_lambda(src):
    """Read a lambda expression; the 'lambda' keyword has already been consumed."""
    params = []
    token = next_token(src)
    while not (isinstance(token, str) and token == ":"):
        if not _is_identifier(token):
            raise _unexpected(token)
        params.append(token)
        token = next_token(src)
        if isinstance(token, str) and token == ",":
            token = next_token(src)
        elif not (isinstance(token, str) and token == ":"):
            raise _unexpected(token)
    body = _read_expr(src)
    return LambdaExpr(params, body)


def _read_primary(src):
    token = next_token(src)
    if isinstance(token, str):
        if token == "lambda":
            return _read_lambda(src)
        if token == "(":
            expr = _read_expr(src)
            closing = next_token(src)
            if not (isinstance(closing, str) and closing == ")"):
                raise _unexpected(closing)
            return expr
        if _is_identifier(token):
            return Name(token)
        raise _unexpected(token)
    if isinstance(token, (int, float)):
        return Literal(token)
    raise _unexpected(token)


def _read_expr(src):
    expr = _read_primary(src)
    while src.has_more() and src.current() == "(":
        src.pop()
        operands = _read_operands(src)
        expr = CallExpr(expr, operands)
    return expr


def read(s: str):
    """Tokenize the string and parse exactly one expression from it."""
    src = Buffer(tokenize(s))
    expr = _read_expr(src)
    if src.has_more():
        raise _unexpected(src.current())
    return expr
