"""Lexical analysis (tokenize) and syntax analysis (parse) for PyCombinator."""

import re

from src.buffer import Buffer
from src.expr import Literal, Name, CallExpr, LambdaExpr

_NUMERAL_RE = re.compile(r"(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?")
_OPERATOR_CHARS = "+-*/%"
_DELIMITERS = ("(", ")", ",", ":")
_KEYWORD = "lambda"


def _is_identifier_start(c):
    return c.isalpha() or c == "_"


def _is_identifier_part(c):
    return c.isalnum() or c == "_"


def tokenize(s):
    """Convert a source string into a list of tokens.

    Numeral tokens are returned as Python int/float; every other token is a str.
    """
    tokens = []
    i = 0
    n = len(s)
    while i < n:
        c = s[i]
        if c.isspace():
            i += 1
            continue
        if ("0" <= c <= "9") or (c == "." and i + 1 < n and "0" <= s[i + 1] <= "9"):
            m = _NUMERAL_RE.match(s, i)
            end = m.end()
            if end < n and (_is_identifier_part(s[end]) or s[end] == "."):
                j = end
                while j < n and (_is_identifier_part(s[j]) or s[j] == "."):
                    j += 1
                raise SyntaxError(f"'{s[i:j]}' is not a numeral")
            text = m.group()
            if any(ch in text for ch in ".eE"):
                tokens.append(float(text))
            else:
                tokens.append(int(text))
            i = end
            continue
        if _is_identifier_start(c):
            j = i + 1
            while j < n and _is_identifier_part(s[j]):
                j += 1
            tokens.append(s[i:j])
            i = j
            continue
        if c in _DELIMITERS or c in _OPERATOR_CHARS:
            tokens.append(c)
            i += 1
            continue
        raise SyntaxError(f"'{c}' is not a token")
    return tokens


def next_token(src: Buffer):
    """Consume and return the next token of the buffer.

    Raises SyntaxError("Incomplete expression") if no tokens remain.
    """
    if not src.has_more():
        raise SyntaxError("Incomplete expression")
    return src.pop()


def _is_numeral(tok):
    return isinstance(tok, (int, float)) and not isinstance(tok, bool)


def _is_name(tok):
    return isinstance(tok, str) and tok not in _DELIMITERS and tok != _KEYWORD


def _expect(src, expected):
    tok = next_token(src)
    if tok != expected:
        raise SyntaxError(f"Expected '{expected}' but got '{tok}'")


def _parse_operands(src):
    """Parse call operands after '(' has been consumed, up to and including ')'."""
    operands = []
    if src.has_more() and src.current() == ")":
        src.pop()
        return operands
    while True:
        operands.append(_parse_expr(src))
        tok = next_token(src)
        if tok == ")":
            return operands
        if tok != ",":
            raise SyntaxError(f"Expected ',' or ')' but got '{tok}'")


def _parse_lambda(src):
    """Parse a lambda expression after the 'lambda' keyword has been consumed."""
    params = []
    if src.has_more() and src.current() == ":":
        src.pop()
    else:
        while True:
            tok = next_token(src)
            if not _is_name(tok):
                raise SyntaxError(f"'{tok}' is not a parameter name")
            if tok in params:
                raise SyntaxError(f"Duplicate parameter '{tok}'")
            params.append(tok)
            tok = next_token(src)
            if tok == ":":
                break
            if tok != ",":
                raise SyntaxError(f"Expected ',' or ':' but got '{tok}'")
    body = _parse_expr(src)
    return LambdaExpr(params, body)


def _parse_expr(src):
    """Parse one expression from the buffer."""
    tok = next_token(src)
    if _is_numeral(tok):
        expr = Literal(tok)
    elif tok == _KEYWORD:
        return _parse_lambda(src)
    elif tok == "(":
        expr = _parse_expr(src)
        _expect(src, ")")
    elif tok in _DELIMITERS:
        raise SyntaxError(f"Unexpected token '{tok}'")
    else:
        expr = Name(tok)
    while src.has_more() and src.current() == "(":
        src.pop()
        operands = _parse_operands(src)
        expr = CallExpr(expr, operands)
    return expr


def read(s: str):
    """Tokenize the string and parse exactly one expression from it."""
    src = Buffer(tokenize(s))
    expr = _parse_expr(src)
    if src.has_more():
        raise SyntaxError(f"Unexpected token '{src.current()}'")
    return expr
