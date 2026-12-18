"""Lexical analysis and syntax analysis for PyCombinator."""
import re
import string

from src.buffer import Buffer
from src.expr import CallExpr, LambdaExpr, Literal, Name

_WHITESPACE = frozenset(" \t\r\n\f\v")
_DELIMITERS = frozenset("(),:")
_DIGITS = frozenset(string.digits)
_IDENT_START = frozenset(string.ascii_letters + "_")
_WORD_CHARS = frozenset(string.ascii_letters + string.digits + "_.")

_NUMERAL_RE = re.compile(r"(?:[0-9]+\.?[0-9]*|\.[0-9]+)(?:[eE][+-]?[0-9]+)?")
_MALFORMED_RE = re.compile(r"[A-Za-z0-9_.]*")
_WORD_RE = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")

_INCOMPLETE = "Incomplete expression"


def tokenize(s):
    """Split source text into tokens.

    Numeral tokens are returned as Python int/float values; every other
    token (delimiters, the keyword 'lambda', identifiers) is a str.
    """
    tokens = []
    i = 0
    n = len(s)
    while i < n:
        c = s[i]
        if c in _WHITESPACE:
            i += 1
        elif c in _DELIMITERS:
            tokens.append(c)
            i += 1
        elif c in _DIGITS or (c == "." and i + 1 < n and s[i + 1] in _DIGITS):
            m = _NUMERAL_RE.match(s, i)
            end = m.end()
            if end < n and s[end] in _WORD_CHARS:
                run_end = _MALFORMED_RE.match(s, i).end()
                raise SyntaxError(f"'{s[i:run_end]}' is not a numeral")
            text = m.group()
            if any(ch in text for ch in ".eE"):
                tokens.append(float(text))
            else:
                tokens.append(int(text))
            i = end
        elif c in _IDENT_START:
            m = _WORD_RE.match(s, i)
            tokens.append(m.group())
            i = m.end()
        else:
            raise SyntaxError(f"'{c}' is not a token")
    return tokens


def next_token(src):
    """Consume and return the next token of the buffer.

    Raises SyntaxError if the buffer is exhausted.
    """
    if not src.has_more():
        raise SyntaxError(_INCOMPLETE)
    return src.pop()


def _peek(src):
    return src.current()


def _is_identifier(tok):
    return (
        isinstance(tok, str)
        and tok != "lambda"
        and _WORD_RE.fullmatch(tok) is not None
    )


def _unexpected(tok):
    return SyntaxError(f"Unexpected token '{tok}'")


def _parse_expr(src):
    """expr := primary ( '(' operands ')' )*"""
    expr = _parse_primary(src)
    while _peek(src) == "(":
        src.pop()
        operands = _parse_operands(src)
        expr = CallExpr(expr, operands)
    return expr


def _parse_primary(src):
    tok = next_token(src)
    if isinstance(tok, (int, float)):
        return Literal(tok)
    if tok == "(":
        expr = _parse_expr(src)
        closing = next_token(src)
        if closing != ")":
            raise _unexpected(closing)
        return expr
    if tok == "lambda":
        params = []
        if _peek(src) == ":":
            src.pop()
        else:
            while True:
                param = next_token(src)
                if not _is_identifier(param):
                    raise _unexpected(param)
                params.append(param)
                sep = next_token(src)
                if sep == ":":
                    break
                if sep != ",":
                    raise _unexpected(sep)
        body = _parse_expr(src)
        return LambdaExpr(params, body)
    if _is_identifier(tok):
        return Name(tok)
    raise _unexpected(tok)


def _parse_operands(src):
    """Parse call operands after the opening '(' has been consumed."""
    operands = []
    if _peek(src) == ")":
        src.pop()
        return operands
    while True:
        operands.append(_parse_expr(src))
        tok = next_token(src)
        if tok == ")":
            return operands
        if tok != ",":
            raise _unexpected(tok)


def read(s):
    """Tokenize the string and parse exactly one expression from it."""
    src = Buffer(tokenize(s))
    if not src.has_more():
        raise SyntaxError(_INCOMPLETE)
    expr = _parse_expr(src)
    if src.has_more():
        raise _unexpected(src.current())
    return expr
