"""Lexical and syntactic analysis for PyCombinator."""
import re

from src.buffer import Buffer
from src.expr import Literal, Name, CallExpr, LambdaExpr

_DELIMITERS = "(),:"
_NUMERAL_RE = re.compile(r"-?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?")


def _is_digit(ch):
    return "0" <= ch <= "9"


def _is_ident_start(ch):
    return (ch.isascii() and ch.isalpha()) or ch == "_"


def _is_ident_char(ch):
    return (ch.isascii() and ch.isalnum()) or ch == "_"


def tokenize(s):
    """Convert a string into tokens.

    Numeral tokens are returned as Python numbers (int or float);
    every other token is returned as a str.
    """
    tokens = []
    i = 0
    n = len(s)
    while i < n:
        c = s[i]
        if c.isspace():
            i += 1
            continue
        if c in _DELIMITERS:
            tokens.append(c)
            i += 1
            continue
        if _is_ident_start(c):
            j = i + 1
            while j < n and _is_ident_char(s[j]):
                j += 1
            tokens.append(s[i:j])
            i = j
            continue
        starts_numeral = (
            _is_digit(c)
            or c == "."
            or (c == "-" and i + 1 < n and (_is_digit(s[i + 1]) or s[i + 1] == "."))
        )
        if starts_numeral:
            j = i + 1
            while j < n:
                ch = s[j]
                if (ch.isascii() and ch.isalnum()) or ch == ".":
                    j += 1
                elif ch in "+-" and s[j - 1] in "eE":
                    j += 1
                else:
                    break
            text = s[i:j]
            if not _NUMERAL_RE.fullmatch(text):
                raise SyntaxError(f"'{text}' is not a numeral")
            if any(ch in text for ch in ".eE"):
                tokens.append(float(text))
            else:
                tokens.append(int(text))
            i = j
            continue
        raise SyntaxError(f"'{c}' is not a token")
    return tokens


def next_token(src: Buffer):
    """Consume and return the next token of the buffer, or None if exhausted."""
    return src.pop()


def _is_numeral(tok):
    return isinstance(tok, (int, float)) and not isinstance(tok, bool)


def _is_identifier(tok):
    if not isinstance(tok, str) or tok == "lambda" or not tok:
        return False
    if not (tok[0] == "_" or (tok[0].isascii() and tok[0].isalpha())):
        return False
    return all(_is_ident_char(ch) for ch in tok)


def _expect(buf, expected):
    tok = buf.current()
    if tok is None:
        raise SyntaxError("Incomplete expression")
    if tok != expected or not isinstance(tok, str):
        raise SyntaxError(f"Expected '{expected}' but got '{tok}'")
    next_token(buf)


def _parse_expr(buf):
    expr = _parse_primary(buf)
    while True:
        tok = buf.current()
        if isinstance(tok, str) and tok == "(":
            next_token(buf)
            operands = _parse_args(buf)
            expr = CallExpr(expr, operands)
        else:
            break
    return expr


def _parse_primary(buf):
    tok = buf.current()
    if tok is None:
        raise SyntaxError("Incomplete expression")
    if _is_numeral(tok):
        next_token(buf)
        return Literal(tok)
    if isinstance(tok, str):
        if tok == "lambda":
            next_token(buf)
            return _parse_lambda(buf)
        if tok == "(":
            next_token(buf)
            expr = _parse_expr(buf)
            _expect(buf, ")")
            return expr
        if _is_identifier(tok):
            next_token(buf)
            return Name(tok)
    raise SyntaxError(f"Unexpected token '{tok}'")


def _parse_args(buf):
    tok = buf.current()
    if tok is None:
        raise SyntaxError("Incomplete expression")
    if isinstance(tok, str) and tok == ")":
        next_token(buf)
        return []
    args = [_parse_expr(buf)]
    while True:
        tok = buf.current()
        if tok is None:
            raise SyntaxError("Incomplete expression")
        if isinstance(tok, str) and tok == ",":
            next_token(buf)
            args.append(_parse_expr(buf))
        else:
            break
    _expect(buf, ")")
    return args


def _parse_lambda(buf):
    params = []
    tok = buf.current()
    if tok is None:
        raise SyntaxError("Incomplete expression")
    if not (isinstance(tok, str) and tok == ":"):
        while True:
            tok = buf.current()
            if tok is None:
                raise SyntaxError("Incomplete expression")
            if not _is_identifier(tok):
                raise SyntaxError(f"'{tok}' is not a valid parameter name")
            if tok in params:
                raise SyntaxError(f"Duplicate parameter '{tok}'")
            next_token(buf)
            params.append(tok)
            tok = buf.current()
            if tok is not None and isinstance(tok, str) and tok == ",":
                next_token(buf)
                continue
            break
    _expect(buf, ":")
    body = _parse_expr(buf)
    return LambdaExpr(params, body)


def read(s: str):
    """Tokenize the string and parse exactly one expression from it."""
    buf = Buffer(tokenize(s))
    if not buf.has_more():
        raise SyntaxError("Incomplete expression")
    expr = _parse_expr(buf)
    leftover = buf.current()
    if leftover is not None:
        raise SyntaxError(f"Unexpected token '{leftover}' after expression")
    return expr
