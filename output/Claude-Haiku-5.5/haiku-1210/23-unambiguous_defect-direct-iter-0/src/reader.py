"""Lexical analysis and syntax analysis for PyCombinator."""

import string

from src.buffer import Buffer
from src.expr import Literal, Name, CallExpr, LambdaExpr

DELIMITERS = ("(", ")", ",", ":")
KEYWORDS = ("lambda",)

_IDENT_START = string.ascii_letters + "_"
_IDENT_BODY = _IDENT_START + string.digits
_DIGITS = string.digits
_NUMERAL_BODY = string.ascii_letters + string.digits + "._"


def _parse_numeral(text):
    """Convert numeral text to an int or float, or raise SyntaxError."""
    try:
        return int(text)
    except ValueError:
        pass
    try:
        return float(text)
    except ValueError:
        raise SyntaxError(f"'{text}' is not a numeral")


def tokenize(s):
    """Split a string into tokens.

    Numerals become Python numbers; every other token becomes a str.
    Whitespace is skipped.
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
        if c in _IDENT_START:
            j = i
            while j < n and s[j] in _IDENT_BODY:
                j += 1
            tokens.append(s[i:j])
            i = j
            continue
        if c in _DIGITS or (c == "." and i + 1 < n and s[i + 1] in _DIGITS):
            j = i
            while j < n:
                ch = s[j]
                if ch in _NUMERAL_BODY:
                    j += 1
                elif ch in "+-" and j > i and s[j - 1] in "eE":
                    j += 1
                else:
                    break
            tokens.append(_parse_numeral(s[i:j]))
            i = j
            continue
        raise SyntaxError(f"'{c}' is not a token")
    return tokens


def next_token(src: Buffer):
    """Consume and return the next token of src.

    Raises SyntaxError("Incomplete expression") if no tokens remain.
    """
    if not src.has_more():
        raise SyntaxError("Incomplete expression")
    return src.pop()


def _is_number(token):
    return isinstance(token, (int, float)) and not isinstance(token, bool)


def _is_identifier(token):
    return (
        isinstance(token, str)
        and token not in DELIMITERS
        and token not in KEYWORDS
    )


def _read_lambda(src: Buffer):
    """Parse the remainder of a lambda expression after the 'lambda' keyword."""
    parameters = []
    if src.current() == ":":
        src.pop()
    else:
        while True:
            tok = next_token(src)
            if not _is_identifier(tok):
                raise SyntaxError(f"'{tok}' is not a valid parameter name")
            parameters.append(tok)
            sep = next_token(src)
            if sep == ":":
                break
            if sep != ",":
                raise SyntaxError(f"'{sep}' is not ',' or ':'")
    body = read_expr(src)
    return LambdaExpr(parameters, body)


def _read_operands(src: Buffer):
    """Parse call operands after an opening parenthesis, through the ')'."""
    operands = []
    if src.current() == ")":
        src.pop()
        return operands
    while True:
        operands.append(read_expr(src))
        sep = next_token(src)
        if sep == ")":
            return operands
        if sep != ",":
            raise SyntaxError(f"'{sep}' is not ',' or ')'")


def read_expr(src: Buffer):
    """Parse one expression from the token buffer src."""
    tok = next_token(src)
    if tok == "lambda" and isinstance(tok, str):
        return _read_lambda(src)
    if _is_number(tok):
        expr = Literal(tok)
    elif tok == "(":
        expr = read_expr(src)
        closing = next_token(src)
        if closing != ")":
            raise SyntaxError(f"Expected ')' but found '{closing}'")
    elif _is_identifier(tok):
        expr = Name(tok)
    else:
        raise SyntaxError(f"'{tok}' cannot start an expression")

    while src.current() == "(":
        src.pop()
        operands = _read_operands(src)
        expr = CallExpr(expr, operands)
    return expr


def read(s: str):
    """Tokenize s and parse one expression from it."""
    src = Buffer(tokenize(s))
    return read_expr(src)
