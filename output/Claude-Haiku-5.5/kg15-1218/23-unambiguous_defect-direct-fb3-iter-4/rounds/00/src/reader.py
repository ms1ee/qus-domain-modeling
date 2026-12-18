"""Lexical analysis and syntax analysis for PyCombinator.

Grammar (informal):

    expr      := 'lambda' [params] ':' expr
               | atom ( '(' [operands] ')' )*
    atom      := NUMBER | NAME | '(' expr ')'
    params    := NAME ( ',' NAME )*
    operands  := expr ( ',' expr )*
"""

import string

from .buffer import Buffer
from .expr import Literal, Name, CallExpr, LambdaExpr

INCOMPLETE_MESSAGE = "Incomplete expression"

DELIMITERS = "(),:"
KEYWORDS = ("lambda",)
DIGITS = string.digits
NAME_START = string.ascii_letters + "_"
NAME_CHARS = NAME_START + string.digits
NUMERAL_CHARS = string.ascii_letters + string.digits + "."


def _syntax_error(message, position=None):
    """Create a SyntaxError whose message is exactly `message`.

    The optional position (0-based index into the source text) is attached
    as an attribute so that callers can display the error location.
    """
    err = SyntaxError(message)
    err.position = position
    return err


def _parse_numeral(text, position):
    """Convert numeral text to a Python int or float."""
    if all(ch in DIGITS for ch in text):
        return int(text)
    try:
        return float(text)
    except ValueError:
        raise _syntax_error(f"'{text}' is not a numeral", position)


def _is_name(token):
    """Return True if token is a valid identifier (not a keyword)."""
    return (
        isinstance(token, str)
        and token not in KEYWORDS
        and len(token) > 0
        and token[0] in NAME_START
    )


def tokenize(s):
    """Split a string into tokens.

    Numeral tokens are returned as Python numbers; every other token is
    returned as a string (identifiers, keywords and delimiters).
    Whitespace is skipped.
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
        elif c in NAME_START:
            j = i + 1
            while j < n and s[j] in NAME_CHARS:
                j += 1
            tokens.append(s[i:j])
            i = j
        elif c in DIGITS or (c == "." and i + 1 < n and s[i + 1] in DIGITS):
            j = i + 1
            while j < n and s[j] in NUMERAL_CHARS:
                j += 1
            tokens.append(_parse_numeral(s[i:j], i))
            i = j
        else:
            raise _syntax_error(f"'{c}' is not a token", i)
    return tokens


def next_token(src):
    """Consume and return the next token of the buffer.

    Raises SyntaxError("Incomplete expression") if no token is left.
    """
    token = src.pop()
    if token is None:
        raise SyntaxError(INCOMPLETE_MESSAGE)
    return token


def _read_lambda(src):
    """Parse 'lambda [params] : expr'. The 'lambda' token is still current."""
    next_token(src)  # consume 'lambda'
    parameters = []
    token = next_token(src)
    if token != ":":
        while True:
            if not _is_name(token):
                raise SyntaxError(f"'{token}' is not a parameter name")
            parameters.append(token)
            token = next_token(src)
            if token == ":":
                break
            if token != ",":
                raise SyntaxError(f"Unexpected token '{token}'")
            token = next_token(src)
    body = _read_expr(src)
    return LambdaExpr(parameters, body)


def _read_operands(src):
    """Parse call operands after '(' has been consumed, through the ')'."""
    operands = []
    if src.current() == ")":
        src.pop()
        return operands
    while True:
        operands.append(_read_expr(src))
        token = next_token(src)
        if token == ")":
            return operands
        if token != ",":
            raise SyntaxError(f"Unexpected token '{token}'")


def _read_atom(src):
    """Parse a literal, a name, or a parenthesized expression."""
    token = next_token(src)
    if isinstance(token, (int, float)):
        return Literal(token)
    if _is_name(token):
        return Name(token)
    if token == "(":
        expr = _read_expr(src)
        closing = next_token(src)
        if closing != ")":
            raise SyntaxError(f"Unexpected token '{closing}'")
        return expr
    raise SyntaxError(f"Unexpected token '{token}'")


def _read_expr(src):
    """Parse one expression from the buffer."""
    token = src.current()
    if token is None:
        raise SyntaxError(INCOMPLETE_MESSAGE)
    if token == "lambda":
        return _read_lambda(src)
    expr = _read_atom(src)
    while src.current() == "(":
        src.pop()
        operands = _read_operands(src)
        expr = CallExpr(expr, operands)
    return expr


def read(s):
    """Tokenize the string and parse exactly one expression from it."""
    src = Buffer(tokenize(s))
    expr = _read_expr(src)
    if src.has_more():
        token = src.current()
        raise SyntaxError(f"Unexpected token '{token}' after expression")
    return expr
