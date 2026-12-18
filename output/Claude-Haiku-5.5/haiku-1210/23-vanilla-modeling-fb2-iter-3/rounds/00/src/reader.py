"""Lexical and syntactic analysis for PyCombinator."""

import re

from src.buffer import Buffer
from src.expr import Literal, Name, CallExpr, LambdaExpr

DELIMITERS = ("(", ")", ",", ":")
KEYWORD = "lambda"

_IDENT_RE = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")
_NUMERAL_CHARS_RE = re.compile(r"[A-Za-z0-9_.+\-]*")
_NUMERAL_RE = re.compile(r"-?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?")
_INT_RE = re.compile(r"-?\d+")
_NUMERAL_START = "0123456789-."


def _to_numeral(text):
    """Convert a numeral text to a Python number, raising SyntaxError if malformed."""
    if not _NUMERAL_RE.fullmatch(text):
        raise SyntaxError(f"'{text}' is not a numeral")
    if _INT_RE.fullmatch(text):
        return int(text)
    return float(text)


def tokenize(s):
    """Split a string into tokens. Numerals become Python numbers; other tokens become str."""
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
        elif c in _NUMERAL_START:
            text = _NUMERAL_CHARS_RE.match(s, i).group()
            tokens.append(_to_numeral(text))
            i += len(text)
        else:
            match = _IDENT_RE.match(s, i)
            if match is None:
                raise SyntaxError(f"'{c}' is not a token")
            tokens.append(match.group())
            i = match.end()
    return tokens


def next_token(src: Buffer):
    """Consume and return the next token from the buffer."""
    if not src.has_more():
        raise SyntaxError("Incomplete expression")
    return src.pop()


def _is_number(tok):
    return isinstance(tok, (int, float))


def _is_name(tok):
    return isinstance(tok, str) and tok not in DELIMITERS and tok != KEYWORD


def _expect(src, expected):
    tok = next_token(src)
    if tok != expected:
        raise SyntaxError(f"Expected '{expected}' but found '{tok}'")


def _read_name(src):
    tok = next_token(src)
    if not _is_name(tok):
        raise SyntaxError(f"Expected a parameter name but found '{tok}'")
    return tok


def _read_primary(src):
    tok = next_token(src)
    if tok == "(":
        expr = _read_expr(src)
        _expect(src, ")")
        return expr
    if tok == KEYWORD:
        parameters = []
        if src.current() != ":":
            parameters.append(_read_name(src))
            while src.current() == ",":
                src.pop()
                parameters.append(_read_name(src))
        _expect(src, ":")
        body = _read_expr(src)
        return LambdaExpr(parameters, body)
    if _is_number(tok):
        return Literal(tok)
    if _is_name(tok):
        return Name(tok)
    raise SyntaxError(f"Unexpected token '{tok}'")


def _read_expr(src):
    expr = _read_primary(src)
    while src.current() == "(":
        src.pop()
        operands = []
        if src.current() != ")":
            operands.append(_read_expr(src))
            while src.current() == ",":
                src.pop()
                operands.append(_read_expr(src))
        _expect(src, ")")
        expr = CallExpr(expr, operands)
    return expr


def read(s: str):
    """Tokenize the string and parse exactly one expression."""
    src = Buffer(tokenize(s))
    expr = _read_expr(src)
    if src.has_more():
        raise SyntaxError(f"Unexpected token '{src.current()}' after expression")
    return expr
