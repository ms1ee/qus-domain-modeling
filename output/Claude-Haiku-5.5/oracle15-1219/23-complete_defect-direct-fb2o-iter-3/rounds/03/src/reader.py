"""Lexical analysis and syntax analysis for PyCombinator."""

import re

from src.buffer import Buffer
from src.expr import Literal, Name, CallExpr, LambdaExpr

DELIMITERS = ("(", ")", ",", ":")
KEYWORDS = ("lambda",)
_NUMERAL_RE = re.compile(r"[+-]?(\d+(\.\d*)?|\.\d+)([eE][+-]?\d+)?")


def _to_number(text):
    if any(c in text for c in ".eE"):
        return float(text)
    return int(text)


def tokenize(s):
    """Convert a string into a list of tokens.

    Numeral tokens are Python numbers (int or float, optionally signed,
    optionally with exponent); every other token is a str.
    """
    tokens = []
    i = 0
    n = len(s)
    while i < n:
        ch = s[i]
        if ch.isspace():
            i += 1
            continue
        if ch in DELIMITERS:
            tokens.append(ch)
            i += 1
            continue
        if ch.isalpha() or ch == "_":
            j = i + 1
            while j < n and (s[j].isalnum() or s[j] == "_"):
                j += 1
            tokens.append(s[i:j])
            i = j
            continue
        starts_numeral = ch.isdigit() or ch == "." or (
            ch in "+-" and i + 1 < n and (s[i + 1].isdigit() or s[i + 1] == "."))
        if starts_numeral:
            j = i + 1
            while j < n:
                c = s[j]
                if c.isalnum() or c == ".":
                    j += 1
                elif c in "+-" and s[j - 1] in "eE":
                    j += 1
                else:
                    break
            text = s[i:j]
            if not _NUMERAL_RE.fullmatch(text):
                raise SyntaxError(f"'{text}' is not a numeral")
            tokens.append(_to_number(text))
            i = j
            continue
        raise SyntaxError(f"'{ch}' is not a token")
    return tokens


def next_token(src: Buffer):
    """Consume and return the next token; raise if the input has ended."""
    tok = src.pop()
    if tok is None:
        raise SyntaxError("Incomplete expression")
    return tok


def _is_name(tok):
    return (isinstance(tok, str)
            and tok not in DELIMITERS
            and tok not in KEYWORDS
            and tok.isidentifier())


def _is_number(tok):
    return isinstance(tok, (int, float)) and not isinstance(tok, bool)


def _expect(src, expected):
    tok = next_token(src)
    if tok != expected:
        raise SyntaxError(f"Expected '{expected}' but got '{tok}'")


def _read_lambda(src):
    params = []
    if src.current() != ":":
        while True:
            tok = next_token(src)
            if not _is_name(tok):
                raise SyntaxError(f"'{tok}' is not a valid parameter name")
            params.append(tok)
            if src.current() == ",":
                src.pop()
                continue
            break
    _expect(src, ":")
    body = _read_expr(src)
    return LambdaExpr(params, body)


def _read_operands(src):
    operands = []
    if src.current() == ")":
        src.pop()
        return operands
    while True:
        operands.append(_read_expr(src))
        tok = next_token(src)
        if tok == ")":
            return operands
        if tok == ",":
            continue
        raise SyntaxError(f"Expected ',' or ')' but got '{tok}'")


def _read_expr(src):
    tok = next_token(src)
    if _is_number(tok):
        head = Literal(tok)
    elif tok == "(":
        head = _read_expr(src)
        _expect(src, ")")
    elif tok == "lambda":
        head = _read_lambda(src)
    elif _is_name(tok):
        head = Name(tok)
    else:
        raise SyntaxError(f"Unexpected token '{tok}'")

    while src.current() == "(":
        src.pop()
        operands = _read_operands(src)
        head = CallExpr(head, operands)
    return head


def read(s: str):
    """Tokenize the string and parse exactly one expression from it."""
    src = Buffer(tokenize(s))
    expr = _read_expr(src)
    if src.current() is not None:
        raise SyntaxError(f"Unexpected token '{src.current()}'")
    return expr
