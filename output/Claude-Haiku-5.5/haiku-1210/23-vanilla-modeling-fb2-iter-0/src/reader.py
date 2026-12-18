"""Lexical and syntax analysis for PyCombinator."""
import re

from src.buffer import Buffer
from src.expr import Literal, Name, CallExpr, LambdaExpr

DELIMITERS = "(),:"
KEYWORDS = {"lambda"}
_IDENT_RE = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")
_NUMERAL_RE = re.compile(r"-?(?:[0-9]+\.?[0-9]*|\.[0-9]+)(?:[eE][-+]?[0-9]+)?")


def _is_digit(c):
    return "0" <= c <= "9"


def _to_number(lexeme):
    if "." in lexeme or "e" in lexeme or "E" in lexeme:
        return float(lexeme)
    return int(lexeme)


def tokenize(s):
    """Split a string into tokens.

    Numerals become Python numbers; every other token becomes a str.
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
        if c.isascii() and (c.isalpha() or c == "_"):
            j = i
            while j < n and s[j].isascii() and (s[j].isalnum() or s[j] == "_"):
                j += 1
            tokens.append(s[i:j])
            i = j
            continue
        is_numeral_start = (
            _is_digit(c)
            or (c == "-" and i + 1 < n and (_is_digit(s[i + 1]) or s[i + 1] == "."))
            or (c == "." and i + 1 < n and _is_digit(s[i + 1]))
        )
        if is_numeral_start:
            j = i + 1
            while j < n and not s[j].isspace() and s[j] not in DELIMITERS:
                j += 1
            lexeme = s[i:j]
            if not _NUMERAL_RE.fullmatch(lexeme):
                raise SyntaxError(f"'{lexeme}' is not a numeral")
            tokens.append(_to_number(lexeme))
            i = j
            continue
        raise SyntaxError(f"'{c}' is not a token")
    return tokens


def next_token(src: Buffer):
    """Return the next token from the buffer, consuming it."""
    if src.current() is None:
        raise SyntaxError("Incomplete expression")
    return src.pop()


def _is_identifier(tok):
    return (isinstance(tok, str) and _IDENT_RE.fullmatch(tok) is not None
            and tok not in KEYWORDS)


def _expect(src, delimiter):
    tok = next_token(src)
    if tok != delimiter:
        raise SyntaxError(f"Unexpected token '{tok}', expected '{delimiter}'")


def _read_lambda(src):
    params = []
    if src.current() != ":":
        while True:
            tok = next_token(src)
            if not _is_identifier(tok):
                raise SyntaxError(f"Unexpected token '{tok}', expected a parameter name")
            params.append(tok)
            if src.current() == ",":
                src.pop()
                continue
            break
    _expect(src, ":")
    body = _read_expr(src)
    return LambdaExpr(params, body)


def _read_primary(src):
    tok = next_token(src)
    if not isinstance(tok, str):
        return Literal(tok)
    if tok == "lambda":
        return _read_lambda(src)
    if tok == "(":
        expr = _read_expr(src)
        _expect(src, ")")
        return expr
    if _is_identifier(tok):
        return Name(tok)
    raise SyntaxError(f"Unexpected token '{tok}'")


def _read_expr(src):
    expr = _read_primary(src)
    while src.current() == "(":
        src.pop()
        operands = []
        if src.current() != ")":
            while True:
                operands.append(_read_expr(src))
                if src.current() == ",":
                    src.pop()
                    continue
                break
        _expect(src, ")")
        expr = CallExpr(expr, operands)
    return expr


def read(s: str):
    """Tokenize the string and parse exactly one expression from it."""
    src = Buffer(tokenize(s))
    expr = _read_expr(src)
    if src.current() is not None:
        raise SyntaxError(f"Unexpected token '{src.current()}'")
    return expr
