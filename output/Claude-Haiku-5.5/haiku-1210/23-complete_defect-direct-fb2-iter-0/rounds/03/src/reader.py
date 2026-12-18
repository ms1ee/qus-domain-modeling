"""Lexical and syntactic analysis for PyCombinator."""

from src.buffer import Buffer
from src.expr import Literal, Name, CallExpr, LambdaExpr

_DIGITS = "0123456789"
_DELIMITERS = "(),:"
_KEYWORDS = ("lambda",)
_SIGNS = "+-"
_SIGN_CONTEXT = ("(", ",", ":")


def _parse_numeral(text):
    """Convert numeral text to an int or float, or raise SyntaxError."""
    if "_" in text or not text.isascii():
        raise SyntaxError(f"'{text}' is not a numeral")
    try:
        return int(text)
    except ValueError:
        pass
    try:
        return float(text)
    except ValueError:
        raise SyntaxError(f"'{text}' is not a numeral")


def _is_word_char(c):
    return (c.isascii() and c.isalnum()) or c in "._"


def _scan_numeral(s, start):
    """Return the end index of the whole numeral-like run starting at start.

    The run contains letters, digits and dots; an exponent sign is included
    when it directly follows e/E and precedes a digit.
    """
    n = len(s)
    j = start
    while j < n:
        c = s[j]
        if _is_word_char(c):
            j += 1
        elif (
            c in "+-"
            and j > start
            and s[j - 1] in "eE"
            and j + 1 < n
            and s[j + 1] in _DIGITS
        ):
            j += 1
        else:
            break
    return j


def tokenize(s):
    """Split a string into tokens.

    Numeral tokens are returned as Python numbers; every other token is a str.
    """
    tokens = []
    i = 0
    n = len(s)
    while i < n:
        c = s[i]
        if c.isspace():
            i += 1
        elif c in _DIGITS or c == ".":
            j = _scan_numeral(s, i)
            tokens.append(_parse_numeral(s[i:j]))
            i = j
        elif (
            c in _SIGNS
            and (not tokens or (isinstance(tokens[-1], str) and tokens[-1] in _SIGN_CONTEXT))
            and i + 1 < n
            and (s[i + 1] in _DIGITS or s[i + 1] == ".")
        ):
            j = _scan_numeral(s, i + 1)
            tokens.append(_parse_numeral(s[i:j]))
            i = j
        elif c.isalpha() or c == "_":
            j = i
            while j < n and (s[j].isalnum() or s[j] == "_"):
                j += 1
            tokens.append(s[i:j])
            i = j
        elif c in _DELIMITERS:
            tokens.append(c)
            i += 1
        else:
            raise SyntaxError(f"'{c}' is not a token")
    return tokens


def next_token(src: Buffer):
    """Consume and return the next token of the buffer."""
    return src.pop()


def _is_numeral(token):
    return isinstance(token, (int, float)) and not isinstance(token, bool)


def _is_name(token):
    return (
        isinstance(token, str)
        and token.isidentifier()
        and token not in _KEYWORDS
    )


def _unexpected(token):
    return SyntaxError(f"Unexpected token '{token}'")


def _parse_expr(src: Buffer):
    token = src.current()
    if token is None:
        raise SyntaxError("Incomplete expression")
    if token == "lambda":
        return _parse_lambda(src)
    expr = _parse_primary(src)
    while src.current() == "(":
        src.pop()
        operands = _parse_arguments(src)
        expr = CallExpr(expr, operands)
    return expr


def _parse_primary(src: Buffer):
    token = next_token(src)
    if _is_numeral(token):
        return Literal(token)
    if token == "(":
        expr = _parse_expr(src)
        close = src.pop()
        if close != ")":
            raise SyntaxError(f"Unexpected token '{close}', expected ')'")
        return expr
    if _is_name(token):
        return Name(token)
    raise _unexpected(token)


def _parse_arguments(src: Buffer):
    """Parse call arguments after the opening parenthesis (inclusive of closing)."""
    operands = []
    if src.current() == ")":
        src.pop()
        return operands
    while True:
        operands.append(_parse_expr(src))
        token = src.pop()
        if token == ")":
            return operands
        if token == ",":
            continue
        raise _unexpected(token)


def _parse_lambda(src: Buffer):
    src.pop()  # consume 'lambda'
    parameters = []
    if src.current() == ":":
        src.pop()
    else:
        while True:
            token = src.pop()
            if not _is_name(token):
                raise _unexpected(token)
            parameters.append(token)
            token = src.pop()
            if token == ":":
                break
            if token != ",":
                raise _unexpected(token)
    body = _parse_expr(src)
    return LambdaExpr(parameters, body)


def read(s: str):
    """Tokenize the string and parse exactly one expression."""
    src = Buffer(tokenize(s))
    expr = _parse_expr(src)
    if src.has_more():
        raise _unexpected(src.current())
    return expr
