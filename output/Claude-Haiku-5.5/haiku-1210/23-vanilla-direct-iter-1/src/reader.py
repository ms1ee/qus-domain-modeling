"""Lexer and parser for PyCombinator source text."""

import re

from src.buffer import Buffer
from src.expr import Literal, Name, CallExpr, LambdaExpr

_DELIMITERS = '(),:'
_NUMERAL_RE = re.compile(r'-?(?:\d+\.\d*|\.\d+|\d+)')


def _take(src: Buffer, pred) -> str:
    """Consume characters from src while pred holds and return them."""
    chars = []
    while True:
        c = src.current()
        if c is None or not pred(c):
            break
        chars.append(src.pop())
    return ''.join(chars)


def next_token(src: Buffer):
    """Read the next token from src.

    Numerals are returned as Python numbers, every other token as str.
    Returns None when the input is exhausted.
    """
    while True:
        c = src.current()
        if c is None:
            return None
        if c.isspace():
            src.pop()
            continue
        break

    if c in _DELIMITERS:
        src.pop()
        return c

    if c.isalpha() or c == '_':
        return _take(src, lambda ch: ch.isalnum() or ch == '_')

    if c.isdigit() or c in '-.':
        text = _take(src, lambda ch: ch.isalnum() or ch in '._-')
        if _NUMERAL_RE.fullmatch(text) is None:
            raise SyntaxError(f"'{text}' is not a numeral")
        if '.' in text:
            return float(text)
        return int(text)

    raise SyntaxError(f"'{c}' is not a token")


def tokenize(s: str) -> list:
    """Convert a string into a list of tokens."""
    src = Buffer(s)
    tokens = []
    while True:
        tok = next_token(src)
        if tok is None:
            break
        tokens.append(tok)
    return tokens


def _is_number(tok) -> bool:
    return isinstance(tok, (int, float)) and not isinstance(tok, bool)


def _is_identifier(tok) -> bool:
    if not isinstance(tok, str) or not tok:
        return False
    if tok in _DELIMITERS or tok == 'lambda':
        return False
    return tok[0].isalpha() or tok[0] == '_'


def _need(tokens, j: int) -> int:
    """Ensure index j is inside tokens, otherwise the expression is incomplete."""
    if j >= len(tokens):
        raise SyntaxError("Incomplete expression")
    return j


def _expect(tokens, j: int, ch: str) -> int:
    """Consume the delimiter ch at index j and return the next index."""
    j = _need(tokens, j)
    if tokens[j] != ch:
        raise SyntaxError(f"Unexpected token '{tokens[j]}'")
    return j + 1


def _parse_args(tokens, i: int):
    """Parse call operands; i is the index right after the opening parenthesis."""
    operands = []
    j = _need(tokens, i)
    if tokens[j] == ')':
        return operands, j + 1
    while True:
        expr, j = _parse_expr(tokens, j)
        operands.append(expr)
        j = _need(tokens, j)
        if tokens[j] == ',':
            j += 1
            continue
        if tokens[j] == ')':
            return operands, j + 1
        raise SyntaxError(f"Unexpected token '{tokens[j]}'")


def _parse_primary(tokens, i: int):
    i = _need(tokens, i)
    tok = tokens[i]

    if _is_number(tok):
        return Literal(tok), i + 1

    if tok == '(':
        expr, j = _parse_expr(tokens, i + 1)
        j = _expect(tokens, j, ')')
        return expr, j

    if tok == 'lambda':
        params = []
        j = _need(tokens, i + 1)
        if tokens[j] != ':':
            while True:
                j = _need(tokens, j)
                if not _is_identifier(tokens[j]):
                    raise SyntaxError(f"Unexpected token '{tokens[j]}'")
                params.append(tokens[j])
                j = _need(tokens, j + 1)
                if tokens[j] == ',':
                    j += 1
                    continue
                break
        j = _expect(tokens, j, ':')
        body, j = _parse_expr(tokens, j)
        return LambdaExpr(params, body), j

    if _is_identifier(tok):
        return Name(tok), i + 1

    raise SyntaxError(f"Unexpected token '{tok}'")


def _parse_expr(tokens, i: int):
    """Parse one expression starting at index i; return (Expr, next_index)."""
    expr, i = _parse_primary(tokens, i)
    while i < len(tokens) and tokens[i] == '(':
        operands, i = _parse_args(tokens, i + 1)
        expr = CallExpr(expr, operands)
    return expr, i


def read(s: str):
    """Tokenize s and parse exactly one expression from it."""
    tokens = tokenize(s)
    expr, i = _parse_expr(tokens, 0)
    if i != len(tokens):
        raise SyntaxError(f"Unexpected token '{tokens[i]}'")
    return expr
