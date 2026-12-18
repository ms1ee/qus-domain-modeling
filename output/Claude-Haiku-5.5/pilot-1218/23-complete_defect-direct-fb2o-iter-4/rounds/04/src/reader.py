"""Lexical and syntactic analysis for PyCombinator."""

import re

from src.buffer import Buffer
from src.expr import Literal, Name, CallExpr, LambdaExpr

_DELIMITERS = {"(", ")", ",", ":"}
_KEYWORDS = {"lambda"}
_INT_RE = re.compile(r"-?[0-9]+")
_FLOAT_RE = re.compile(r"-?(?:[0-9]+\.?[0-9]*|\.[0-9]+)(?:[eE][+-]?[0-9]+)?")


def _is_digit(c):
    return "0" <= c <= "9"


def _is_word_char(c):
    return c.isascii() and (c.isalnum() or c == "_")


def _is_ident_start(c):
    return c.isascii() and (c.isalpha() or c == "_")


def _starts_number(s, i):
    """Return True if a numeral begins at position i of s."""
    n = len(s)
    c = s[i]
    if _is_digit(c):
        return True
    if c == "." and i + 1 < n and _is_digit(s[i + 1]):
        return True
    if c == "-" and i + 1 < n:
        if _is_digit(s[i + 1]):
            return True
        if s[i + 1] == "." and i + 2 < n and _is_digit(s[i + 2]):
            return True
    return False


def _parse_numeral(text):
    if _INT_RE.fullmatch(text):
        return int(text)
    if _FLOAT_RE.fullmatch(text):
        return float(text)
    raise SyntaxError(f"'{text}' is not a numeral")


def tokenize(s):
    """Split s into tokens. Numerals become Python numbers, others become str."""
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
        elif _starts_number(s, i):
            j = i + 1
            while j < n:
                ch = s[j]
                if _is_word_char(ch) or ch == ".":
                    j += 1
                elif ch in "+-" and s[j - 1] in "eE" and j + 1 < n and _is_digit(s[j + 1]):
                    j += 1
                else:
                    break
            tokens.append(_parse_numeral(s[i:j]))
            i = j
        elif _is_ident_start(c):
            j = i + 1
            while j < n and _is_word_char(s[j]):
                j += 1
            tokens.append(s[i:j])
            i = j
        else:
            raise SyntaxError(f"'{c}' is not a token")
    return tokens


def _is_identifier(tok):
    return isinstance(tok, str) and tok not in _DELIMITERS and tok not in _KEYWORDS


def next_token(src: Buffer):
    """Consume and return the next token; raise if the input is exhausted."""
    if not src.has_more():
        raise SyntaxError("Incomplete expression")
    return src.pop()


def _read_lambda(src):
    params = []
    while src.current() != ":":
        tok = next_token(src)
        if not _is_identifier(tok):
            raise SyntaxError(f"Unexpected token '{tok}'")
        params.append(tok)
        if src.current() == ",":
            src.pop()
        elif src.current() != ":":
            nxt = src.current()
            if nxt is None:
                raise SyntaxError("Incomplete expression")
            raise SyntaxError(f"Unexpected token '{nxt}'")
    src.pop()  # consume ':'
    body = read_expr(src)
    return LambdaExpr(params, body)


def _read_primary(src):
    tok = next_token(src)
    if isinstance(tok, (int, float)):
        return Literal(tok)
    if tok == "lambda":
        return _read_lambda(src)
    if tok == "(":
        expr = read_expr(src)
        closing = next_token(src)
        if closing != ")":
            raise SyntaxError(f"Unexpected token '{closing}'")
        return expr
    if tok in _DELIMITERS:
        raise SyntaxError(f"Unexpected token '{tok}'")
    return Name(tok)


def read_expr(src: Buffer):
    """Parse one expression from the buffer, including trailing call expressions."""
    expr = _read_primary(src)
    while src.current() == "(":
        src.pop()
        operands = []
        if src.current() == ")":
            src.pop()
        else:
            while True:
                operands.append(read_expr(src))
                tok = next_token(src)
                if tok == ")":
                    break
                if tok != ",":
                    raise SyntaxError(f"Unexpected token '{tok}'")
        expr = CallExpr(expr, operands)
    return expr


def read(s: str):
    """Tokenize s and parse exactly one expression."""
    src = Buffer(tokenize(s))
    if not src.has_more():
        raise SyntaxError("Incomplete expression")
    expr = read_expr(src)
    if src.has_more():
        raise SyntaxError(f"Unexpected token '{src.current()}'")
    return expr
