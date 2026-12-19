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


def _syntax_error(message, offset):
    """Create a SyntaxError carrying a 1-based column in its offset attribute."""
    err = SyntaxError(message)
    err.offset = offset
    return err


def _tokenize_positions(s):
    """Tokenize s, returning a list of (token, zero-based start position) pairs."""
    pairs = []
    i = 0
    n = len(s)
    while i < n:
        c = s[i]
        if c.isspace():
            i += 1
        elif c in _DELIMITERS:
            pairs.append((c, i))
            i += 1
        elif c.isascii() and (
            c.isdigit()
            or c == "."
            or (
                c in "+-"
                and i + 1 < n
                and s[i + 1].isascii()
                and (s[i + 1].isdigit() or s[i + 1] == ".")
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
                raise _syntax_error(f"'{text}' is not a numeral", start + 1)
            if any(ch in text for ch in ".eE"):
                pairs.append((float(text), start))
            else:
                pairs.append((int(text), start))
            i = j
        elif c.isascii() and (c.isalpha() or c == "_"):
            j = i + 1
            while j < n and _is_word_char(s[j]):
                j += 1
            pairs.append((s[i:j], i))
            i = j
        else:
            raise _syntax_error(f"'{c}' is not a token", i + 1)
    return pairs


def tokenize(s):
    """Convert a string into a list of tokens.

    Numeral tokens are returned as Python numbers (int or float); every other
    token (delimiters, keywords and identifiers) is returned as a str.
    """
    return [token for token, _ in _tokenize_positions(s)]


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
    pairs = _tokenize_positions(s)
    tokens = [token for token, _ in pairs]
    positions = [pos for _, pos in pairs]
    src = Buffer(tokens)

    try:
        expr = _read_expr(src)
    except SyntaxError as err:
        if getattr(err, "offset", None) is None:
            if str(err) == "Incomplete expression":
                err.offset = len(s) + 1
            elif positions:
                idx = min(max(src.index - 1, 0), len(positions) - 1)
                err.offset = positions[idx] + 1
        raise

    if src.has_more():
        err = _unexpected(src.current())
        err.offset = positions[src.index] + 1
        raise err
    return expr
