"""Lexical and syntactic analysis for PyCombinator source text."""

import re
import string

from .buffer import Buffer
from .expr import CallExpr, LambdaExpr, Literal, Name

DELIMITERS = "(),:"
OPERATOR_CHARS = "+-*/%"
INCOMPLETE = "Incomplete expression"

_IDENT_START = string.ascii_letters + "_"
_IDENT_CHARS = _IDENT_START + string.digits
_INT_PATTERN = re.compile(r"[0-9]+")
_FLOAT_PATTERN = re.compile(r"(?:[0-9]+\.[0-9]*|\.[0-9]+|[0-9]+)(?:[eE][+-]?[0-9]+)?")


def _next_is_digit(src):
    nxt = src.peek()
    return nxt is not None and nxt in string.digits


def _read_numeral(src):
    """Consume a numeral-like run of characters and convert it to a Python number."""
    chars = []
    while True:
        ch = src.current()
        if ch is None:
            break
        if ch.isalnum() or ch in "._":
            chars.append(src.pop())
        elif ch in "+-" and chars and chars[-1] in "eE":
            chars.append(src.pop())
        else:
            break
    text = "".join(chars)
    if _INT_PATTERN.fullmatch(text):
        return int(text)
    if _FLOAT_PATTERN.fullmatch(text):
        return float(text)
    raise SyntaxError(f"'{text}' is not a numeral")


def next_token(src):
    """Read the next token from a character Buffer, skipping whitespace.

    Returns a str for names, keywords and delimiters/operators, a Python number
    for numerals, or None when the input is exhausted.
    """
    while src.current() is not None and src.current().isspace():
        src.pop()
    ch = src.current()
    if ch is None:
        return None
    if ch in DELIMITERS or ch in OPERATOR_CHARS:
        return src.pop()
    if ch in string.digits or (ch == "." and _next_is_digit(src)):
        return _read_numeral(src)
    if ch in _IDENT_START:
        chars = []
        while src.current() is not None and src.current() in _IDENT_CHARS:
            chars.append(src.pop())
        return "".join(chars)
    raise SyntaxError(f"'{ch}' is not a token")


def tokenize(s):
    """Convert source text into a list of tokens.

    A '-' directly followed by a numeral is read as a negative numeral when it
    appears at the start of input or after '(', ',' or ':'.
    """
    src = Buffer(s)
    tokens = []
    while True:
        while src.current() is not None and src.current().isspace():
            src.pop()
        if (
            src.current() == "-"
            and _next_is_digit(src)
            and (not tokens or tokens[-1] in ("(", ",", ":"))
        ):
            src.pop()
            tokens.append(-_read_numeral(src))
            continue
        token = next_token(src)
        if token is None:
            break
        tokens.append(token)
    return tokens


def _expect(src, delimiter):
    tok = src.current()
    if tok is None:
        raise SyntaxError(INCOMPLETE)
    if tok != delimiter:
        raise SyntaxError(f"Expected '{delimiter}' but found '{tok}'")
    src.pop()


def _is_parameter(tok):
    return isinstance(tok, str) and tok.isidentifier() and tok != "lambda"


def _parse_lambda(src):
    src.pop()  # consume 'lambda'
    params = []
    if src.current() is None:
        raise SyntaxError(INCOMPLETE)
    if src.current() != ":":
        while True:
            tok = src.current()
            if tok is None:
                raise SyntaxError(INCOMPLETE)
            if not _is_parameter(tok):
                raise SyntaxError(f"'{tok}' is not a valid parameter name")
            if tok in params:
                raise SyntaxError(f"Duplicate parameter '{tok}'")
            src.pop()
            params.append(tok)
            tok = src.current()
            if tok is None:
                raise SyntaxError(INCOMPLETE)
            if tok == ",":
                src.pop()
                continue
            if tok == ":":
                break
            raise SyntaxError(f"Expected ',' or ':' but found '{tok}'")
    _expect(src, ":")
    body = _parse_expr(src)
    return LambdaExpr(params, body)


def _parse_operands(src):
    """Parse call arguments; the opening '(' has already been consumed."""
    operands = []
    if src.current() == ")":
        src.pop()
        return operands
    while True:
        operands.append(_parse_expr(src))
        tok = src.current()
        if tok is None:
            raise SyntaxError(INCOMPLETE)
        if tok == ",":
            src.pop()
            continue
        if tok == ")":
            src.pop()
            return operands
        raise SyntaxError(f"Expected ',' or ')' but found '{tok}'")


def _parse_expr(src):
    tok = src.current()
    if tok is None:
        raise SyntaxError(INCOMPLETE)
    if tok == "lambda":
        expr = _parse_lambda(src)
    elif isinstance(tok, (int, float)):
        src.pop()
        expr = Literal(tok)
    elif tok == "-" and isinstance(src.peek(), (int, float)):
        src.pop()
        number = src.pop()
        expr = Literal(-number)
    elif tok == "(":
        src.pop()
        expr = _parse_expr(src)
        _expect(src, ")")
    elif tok in (")", ",", ":"):
        raise SyntaxError(f"Unexpected '{tok}'")
    else:
        src.pop()
        expr = Name(tok)
    while src.current() == "(":
        src.pop()
        operands = _parse_operands(src)
        expr = CallExpr(expr, operands)
    return expr


def read(s):
    """Tokenize the source text and parse one expression from it.

    Tokens following the first complete expression are ignored.
    """
    tokens = tokenize(s)
    if not tokens:
        raise SyntaxError(INCOMPLETE)
    src = Buffer(tokens)
    return _parse_expr(src)
