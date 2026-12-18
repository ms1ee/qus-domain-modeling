"""Lexical analysis and syntax analysis for PyCombinator.

Grammar (informal):
    expr      := primary ( '(' [ expr { ',' expr } ] ')' )*
    primary   := NUMBER | NAME | '(' expr ')' | lambda_expr
    lambda_expr := 'lambda' [ NAME { ',' NAME } ] ':' expr
"""

import re
import string

from src.buffer import Buffer
from src.expr import Literal, Name, CallExpr, LambdaExpr

DELIMITERS = ("(", ")", ",", ":")
KEYWORDS = ("lambda",)
DIGITS = "0123456789"
SYMBOL_CHARS = frozenset(
    string.ascii_letters + string.digits + "_.+-*/%<>=!&|^~?"
)
NUMERAL_RE = re.compile(r"[+-]?(?:[0-9]+\.?[0-9]*|\.[0-9]+)(?:[eE][+-]?[0-9]+)?")


def _make_token(text):
    """Turn a run of symbol characters into a numeral or a name."""
    body = text[1:] if text[0] in "+-" else text
    starts_numeral = bool(body) and (
        body[0] in DIGITS
        or (body[0] == "." and len(body) > 1 and body[1] in DIGITS)
    )
    if not starts_numeral:
        return text
    if not NUMERAL_RE.fullmatch(text):
        raise SyntaxError(f"'{text}' is not a numeral")
    if any(c in text for c in ".eE"):
        return float(text)
    return int(text)


def tokenize(s):
    """Split a string into tokens.

    Numerals become Python int/float objects; every other token is a str.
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
        elif c in SYMBOL_CHARS:
            j = i + 1
            while j < n and s[j] in SYMBOL_CHARS:
                j += 1
            tokens.append(_make_token(s[i:j]))
            i = j
        else:
            raise SyntaxError(f"'{c}' is not a token")
    return tokens


def next_token(src: Buffer):
    """Consume and return the next token of the buffer."""
    if not src.has_more():
        raise SyntaxError("Incomplete expression")
    return src.pop()


def _is_name(token):
    return (
        isinstance(token, str)
        and token not in DELIMITERS
        and token not in KEYWORDS
    )


def _parse_lambda(src):
    """Parse the part of a lambda expression after the 'lambda' keyword."""
    params = []
    if src.current() == ":":
        src.pop()
    else:
        while True:
            tok = next_token(src)
            if not _is_name(tok):
                raise SyntaxError(f"'{tok}' is not a valid parameter name")
            if tok in params:
                raise SyntaxError(f"Duplicate parameter name '{tok}'")
            params.append(tok)
            nxt = next_token(src)
            if nxt == ":":
                break
            if nxt != ",":
                raise SyntaxError(f"Unexpected '{nxt}' in lambda parameter list")
    body = _parse_expr(src)
    return LambdaExpr(params, body)


def _parse_operands(src):
    """Parse call operands; the opening '(' has already been consumed."""
    operands = []
    if src.current() == ")":
        src.pop()
        return operands
    while True:
        operands.append(_parse_expr(src))
        tok = next_token(src)
        if tok == ")":
            return operands
        if tok != ",":
            raise SyntaxError(f"Expected ',' or ')' but got '{tok}'")


def _parse_expr(src):
    tok = next_token(src)
    if isinstance(tok, (int, float)):
        expr = Literal(tok)
    elif tok == "lambda":
        return _parse_lambda(src)
    elif tok == "(":
        expr = _parse_expr(src)
        closing = next_token(src)
        if closing != ")":
            raise SyntaxError(f"Expected ')' but got '{closing}'")
    elif _is_name(tok):
        expr = Name(tok)
    else:
        raise SyntaxError(f"Unexpected token '{tok}'")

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
        raise SyntaxError(f"Unexpected '{src.current()}' after expression")
    return expr
