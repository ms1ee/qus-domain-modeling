"""Lexical analysis and parsing of PyCombinator source text."""

import re

from src.buffer import Buffer
from src.expr import CallExpr, Expr, LambdaExpr, Literal, Name

_NAME_RE = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")
_NUMERAL_RE = re.compile(r"-?(?:[0-9]+(?:\.[0-9]+)?|\.[0-9]+)")
_KEYWORDS = ("fn", "lambda")
_DELIMITERS = "(),:"


def _is_ascii_alpha(c):
    return ("a" <= c <= "z") or ("A" <= c <= "Z")


def _is_ascii_digit(c):
    return "0" <= c <= "9"


def _is_ident_start(c):
    return _is_ascii_alpha(c) or c == "_"


def _is_ident_char(c):
    return _is_ascii_alpha(c) or _is_ascii_digit(c) or c == "_"


def _is_numeral_char(c):
    return _is_ascii_alpha(c) or _is_ascii_digit(c) or c in "._-"


def _to_number(text):
    if "." in text:
        return float(text)
    return int(text)


def tokenize(s):
    """Split a string into tokens.

    Numerals become Python numbers; every other token is a string.
    Raises SyntaxError for characters that cannot start any token and for
    malformed numerals.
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
        elif _is_ident_start(c):
            j = i
            while j < n and _is_ident_char(s[j]):
                j += 1
            tokens.append(s[i:j])
            i = j
        elif _is_ascii_digit(c) or c in "-.":
            j = i
            while j < n and _is_numeral_char(s[j]):
                j += 1
            text = s[i:j]
            if not _NUMERAL_RE.fullmatch(text):
                raise SyntaxError(f"'{text}' is not a numeral")
            tokens.append(_to_number(text))
            i = j
        else:
            raise SyntaxError(f"'{c}' is not a token")
    return tokens


def next_token(src: Buffer):
    """Consume and return the next token from the buffer."""
    if not src.has_more():
        raise SyntaxError("Incomplete expression")
    return src.pop()


def _is_punct(token, symbol):
    return isinstance(token, str) and token == symbol


def _is_keyword(token):
    return isinstance(token, str) and token in _KEYWORDS


def _is_name(token):
    return (
        isinstance(token, str)
        and token not in _KEYWORDS
        and _NAME_RE.fullmatch(token) is not None
    )


def _unexpected(token):
    return SyntaxError(f"Unexpected token '{token}'")


def _parse_param_list(src: Buffer):
    """Parse one or more comma-separated parameter names."""
    parameters = []
    while True:
        name = next_token(src)
        if not _is_name(name):
            raise _unexpected(name)
        parameters.append(name)
        if _is_punct(src.current(), ","):
            next_token(src)
            continue
        break
    return parameters


def _parse_lambda(src: Buffer) -> Expr:
    """Parse the part of a lambda after its keyword.

    Accepted forms:
        fn: body
        fn x, y: body
        fn(x, y): body
        fn(): body
    """
    parameters = []
    if _is_punct(src.current(), "("):
        next_token(src)
        if _is_punct(src.current(), ")"):
            next_token(src)
        else:
            parameters = _parse_param_list(src)
            closing = next_token(src)
            if not _is_punct(closing, ")"):
                raise _unexpected(closing)
    elif _is_name(src.current()):
        parameters = _parse_param_list(src)
    colon = next_token(src)
    if not _is_punct(colon, ":"):
        raise _unexpected(colon)
    body = _parse_expr(src)
    return LambdaExpr(parameters, body)


def _parse_primary(src: Buffer) -> Expr:
    token = next_token(src)
    if isinstance(token, (int, float)):
        return Literal(token)
    if _is_punct(token, "("):
        expr = _parse_expr(src)
        closing = next_token(src)
        if not _is_punct(closing, ")"):
            raise _unexpected(closing)
        return expr
    if _is_keyword(token):
        return _parse_lambda(src)
    if _is_name(token):
        return Name(token)
    raise _unexpected(token)


def _parse_expr(src: Buffer) -> Expr:
    expr = _parse_primary(src)
    while src.has_more() and _is_punct(src.current(), "("):
        next_token(src)
        operands = []
        if _is_punct(src.current(), ")"):
            next_token(src)
        else:
            while True:
                operands.append(_parse_expr(src))
                token = next_token(src)
                if _is_punct(token, ","):
                    continue
                if _is_punct(token, ")"):
                    break
                raise _unexpected(token)
        expr = CallExpr(expr, operands)
    return expr


def read(s: str) -> Expr:
    """Tokenize the string and parse exactly one expression from it."""
    buffer = Buffer(tokenize(s))
    expr = _parse_expr(buffer)
    if buffer.has_more():
        raise _unexpected(buffer.current())
    return expr
