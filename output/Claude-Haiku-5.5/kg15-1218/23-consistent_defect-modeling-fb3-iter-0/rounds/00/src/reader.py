"""Lexical analysis and parsing of PyCombinator source text."""

import re

from src.buffer import Buffer
from src.expr import CallExpr, LambdaExpr, Literal, Name

DELIMITERS = {"(", ")", ",", ":"}
KEYWORDS = {"lambda", "fn"}

_NUMERAL_RE = re.compile(r"-?(?:[0-9]+\.[0-9]*|\.[0-9]+|[0-9]+)")


def _is_ascii_letter(ch):
    return ("a" <= ch <= "z") or ("A" <= ch <= "Z")


def _is_ascii_digit(ch):
    return "0" <= ch <= "9"


def _is_word_char(ch):
    return ch == "_" or _is_ascii_letter(ch) or _is_ascii_digit(ch)


def tokenize(s):
    """Split source text into tokens.

    Numeral tokens are returned as Python numbers (int or float); every
    other token is returned as a str.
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
        elif _is_ascii_letter(c) or c == "_":
            j = i + 1
            while j < n and _is_word_char(s[j]):
                j += 1
            tokens.append(s[i:j])
            i = j
        elif _is_ascii_digit(c) or c == "." or (
            c == "-" and i + 1 < n and (_is_ascii_digit(s[i + 1]) or s[i + 1] == ".")
        ):
            j = i + 1 if c == "-" else i
            while j < n and (_is_word_char(s[j]) or s[j] == "."):
                j += 1
            text = s[i:j]
            if not _NUMERAL_RE.fullmatch(text):
                raise SyntaxError(f"'{text}' is not a numeral")
            if "." in text:
                tokens.append(float(text))
            else:
                tokens.append(int(text))
            i = j
        else:
            raise SyntaxError(f"'{c}' is not a token")
    return tokens


def next_token(src: Buffer):
    """Consume and return the next token from the buffer."""
    return src.pop()


def _is_numeral(tok):
    return isinstance(tok, (int, float)) and not isinstance(tok, bool)


def _is_identifier(tok):
    return (
        isinstance(tok, str)
        and tok != ""
        and (tok[0] == "_" or _is_ascii_letter(tok[0]))
        and tok not in KEYWORDS
    )


def _unexpected(tok):
    return SyntaxError(f"Unexpected token '{tok}'")


def _expect(src, expected):
    tok = next_token(src)
    if tok != expected:
        raise _unexpected(tok)


def _parse_lambda(src):
    params = []
    if src.has_more() and src.current() == ":":
        src.pop()
    else:
        while True:
            tok = next_token(src)
            if not _is_identifier(tok):
                raise _unexpected(tok)
            params.append(tok)
            tok = next_token(src)
            if tok == ",":
                continue
            if tok == ":":
                break
            raise _unexpected(tok)
    body = _parse_expr(src)
    return LambdaExpr(params, body)


def _parse_expr(src):
    tok = next_token(src)
    if _is_numeral(tok):
        expr = Literal(tok)
    elif isinstance(tok, str) and tok in KEYWORDS:
        expr = _parse_lambda(src)
    elif tok == "(":
        expr = _parse_expr(src)
        _expect(src, ")")
    elif _is_identifier(tok):
        expr = Name(tok)
    else:
        raise _unexpected(tok)

    while src.has_more() and src.current() == "(":
        src.pop()
        operands = []
        if src.has_more() and src.current() == ")":
            src.pop()
        else:
            while True:
                operands.append(_parse_expr(src))
                tok = next_token(src)
                if tok == ",":
                    continue
                if tok == ")":
                    break
                raise _unexpected(tok)
        expr = CallExpr(expr, operands)
    return expr


def read(s: str):
    """Tokenize the string and parse exactly one expression from it."""
    tokens = tokenize(s)
    if not tokens:
        raise SyntaxError("Incomplete expression")
    buf = Buffer(tokens)
    expr = _parse_expr(buf)
    if buf.has_more():
        raise _unexpected(buf.current())
    return expr
