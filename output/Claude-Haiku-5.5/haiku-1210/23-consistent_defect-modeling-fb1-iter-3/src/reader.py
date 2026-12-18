"""Lexical analysis (tokenize) and syntax analysis (parse) for PyCombinator.

Grammar:
    expr    := atom ( '(' [ expr (',' expr)* ] ')' )*
    atom    := NUMERAL | NAME | '(' expr ')' | ('lambda' | 'fn') params ':' expr
    params  := [ NAME (',' NAME)* ]
"""

import re

from src.buffer import Buffer
from src.expr import Literal, Name, CallExpr, LambdaExpr

_KEYWORDS = ("lambda", "fn")
_NUMERAL_RE = re.compile(r"-?(?:\d+\.\d*|\.\d+|\d+)")


def _is_digit(c):
    return "0" <= c <= "9"


def _is_number(token):
    return isinstance(token, (int, float)) and not isinstance(token, bool)


def _is_identifier(token):
    return (
        isinstance(token, str)
        and len(token) > 0
        and (token[0].isalpha() or token[0] == "_")
        and token not in _KEYWORDS
    )


def tokenize(s):
    """Split source text into tokens.

    Numerals become Python numbers (int or float); every other token is a str.
    Whitespace is skipped.
    """
    tokens = []
    i = 0
    n = len(s)
    while i < n:
        c = s[i]
        if c.isspace():
            i += 1
            continue
        if c in "(),:":
            tokens.append(c)
            i += 1
            continue
        starts_numeral = (
            _is_digit(c)
            or (c == "-" and i + 1 < n and (_is_digit(s[i + 1]) or s[i + 1] == "."))
            or (c == "." and i + 1 < n and _is_digit(s[i + 1]))
        )
        if starts_numeral:
            j = i + 1
            while j < n and (s[j].isalnum() or s[j] in "._"):
                j += 1
            text = s[i:j]
            if not _NUMERAL_RE.fullmatch(text):
                raise SyntaxError(f"'{text}' is not a numeral")
            if "." in text:
                tokens.append(float(text))
            else:
                tokens.append(int(text))
            i = j
            continue
        if c.isalpha() or c == "_":
            j = i + 1
            while j < n and (s[j].isalnum() or s[j] == "_"):
                j += 1
            tokens.append(s[i:j])
            i = j
            continue
        raise SyntaxError(f"'{c}' is not a token")
    return tokens


def next_token(src: Buffer):
    """Consume and return the next token of the buffer."""
    if not src.has_more():
        raise SyntaxError("Incomplete expression")
    return src.pop()


def _read_lambda(src):
    params = []
    if not (src.has_more() and src.current() == ":"):
        while True:
            name = next_token(src)
            if not _is_identifier(name):
                raise SyntaxError(f"Unexpected token '{name}'")
            params.append(name)
            if src.has_more() and src.current() == ",":
                src.pop()
                continue
            break
    colon = next_token(src)
    if colon != ":":
        raise SyntaxError(f"Unexpected token '{colon}'")
    body = _read_expr(src)
    return LambdaExpr(params, body)


def _read_atom(src):
    token = next_token(src)
    if _is_number(token):
        return Literal(token)
    if token == "(":
        expr = _read_expr(src)
        closing = next_token(src)
        if closing != ")":
            raise SyntaxError(f"Unexpected token '{closing}'")
        return expr
    if isinstance(token, str) and token in _KEYWORDS:
        return _read_lambda(src)
    if _is_identifier(token):
        return Name(token)
    raise SyntaxError(f"Unexpected token '{token}'")


def _read_expr(src):
    expr = _read_atom(src)
    while src.has_more() and src.current() == "(":
        src.pop()
        operands = []
        if src.has_more() and src.current() == ")":
            src.pop()
        else:
            while True:
                operands.append(_read_expr(src))
                token = next_token(src)
                if token == ")":
                    break
                if token != ",":
                    raise SyntaxError(f"Unexpected token '{token}'")
        expr = CallExpr(expr, operands)
    return expr


def read(s: str):
    """Tokenize the string and parse exactly one expression from it."""
    src = Buffer(tokenize(s))
    expr = _read_expr(src)
    if src.has_more():
        raise SyntaxError(f"Unexpected token '{src.current()}'")
    return expr
