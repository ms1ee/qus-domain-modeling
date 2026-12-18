"""Lexical and syntax analysis for PyCombinator.

Grammar:
    expr      := primary ( '(' [ expr ( ',' expr )* ] ')' )*
    primary   := NUMBER
               | NAME
               | '(' expr ')'
               | 'lambda' [ NAME ( ',' NAME )* ] ':' expr
"""

import re

from src.buffer import Buffer
from src.expr import Literal, Name, CallExpr, LambdaExpr

DELIMITERS = ('(', ')', ',', ':')
KEYWORDS = ('lambda',)

_ASCII_DIGITS = '0123456789'
_NUMERAL_PATTERN = re.compile(r'[+-]?(?:\d+\.?\d*|\.\d+)(?:[eE][+-]?\d+)?')


def _is_ident_start(c):
    return c == '_' or ('a' <= c <= 'z') or ('A' <= c <= 'Z')


def _is_ident_part(c):
    return _is_ident_start(c) or c in _ASCII_DIGITS


def _is_numeral_start(c):
    return c in _ASCII_DIGITS or c in '+-.'


def _is_numeral_part(c):
    return _is_ident_part(c) or c == '.'


def _parse_numeral(text):
    """Convert numeral text to a Python int or float, or raise SyntaxError."""
    if not _NUMERAL_PATTERN.fullmatch(text):
        raise SyntaxError(f"'{text}' is not a numeral")
    if any(ch in text for ch in '.eE'):
        return float(text)
    return int(text)


def tokenize(s):
    """Split source text into tokens.

    Numeral tokens are returned as Python numbers; every other token is a str.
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
        elif _is_ident_start(c):
            j = i + 1
            while j < n and _is_ident_part(s[j]):
                j += 1
            tokens.append(s[i:j])
            i = j
        elif _is_numeral_start(c):
            j = i + 1
            while j < n:
                d = s[j]
                if _is_numeral_part(d):
                    j += 1
                elif d in '+-' and s[j - 1] in 'eE':
                    # exponent sign such as 1e-5
                    j += 1
                else:
                    break
            text = s[i:j]
            tokens.append(_parse_numeral(text))
            i = j
        else:
            raise SyntaxError(f"'{c}' is not a token")
    return tokens


def _is_token(tok, text):
    return isinstance(tok, str) and tok == text


def _is_number(tok):
    return isinstance(tok, (int, float)) and not isinstance(tok, bool)


def _is_name(tok):
    return (isinstance(tok, str) and tok != '' and _is_ident_start(tok[0])
            and tok not in KEYWORDS)


def _expect(src, text):
    if src.empty():
        raise SyntaxError("Incomplete expression")
    tok = src.pop()
    if not _is_token(tok, text):
        raise SyntaxError(f"Expected '{text}' but found '{tok}'")


def _parse_operands(src):
    """Parse call operands after an opening '(' has been consumed."""
    operands = []
    if src.empty():
        raise SyntaxError("Incomplete expression")
    if _is_token(src.current(), ')'):
        src.pop()
        return operands
    while True:
        operands.append(next_token(src))
        if src.empty():
            raise SyntaxError("Incomplete expression")
        tok = src.pop()
        if _is_token(tok, ')'):
            return operands
        if not _is_token(tok, ','):
            raise SyntaxError(f"Expected ',' or ')' but found '{tok}'")


def _parse_lambda(src):
    """Parse a lambda expression after the 'lambda' keyword has been consumed."""
    params = []
    if src.empty():
        raise SyntaxError("Incomplete expression")
    if not _is_token(src.current(), ':'):
        while True:
            if src.empty():
                raise SyntaxError("Incomplete expression")
            tok = src.pop()
            if not _is_name(tok):
                raise SyntaxError(f"'{tok}' is not a valid parameter name")
            params.append(tok)
            if src.empty():
                raise SyntaxError("Incomplete expression")
            if _is_token(src.current(), ','):
                src.pop()
                continue
            break
    _expect(src, ':')
    body = next_token(src)
    return LambdaExpr(params, body)


def _parse_primary(src):
    if src.empty():
        raise SyntaxError("Incomplete expression")
    tok = src.pop()
    if _is_number(tok):
        return Literal(tok)
    if _is_token(tok, '('):
        expr = next_token(src)
        _expect(src, ')')
        return expr
    if _is_token(tok, 'lambda'):
        return _parse_lambda(src)
    if _is_name(tok):
        return Name(tok)
    raise SyntaxError(f"Unexpected token '{tok}'")


def next_token(src):
    """Parse one expression starting at the buffer's current position.

    Consumes the tokens of that expression from `src` and returns the Expr.
    """
    expr = _parse_primary(src)
    while _is_token(src.current(), '('):
        src.pop()
        operands = _parse_operands(src)
        expr = CallExpr(expr, operands)
    return expr


def read(s):
    """Tokenize the string and parse exactly one expression from it."""
    src = Buffer(tokenize(s))
    expr = next_token(src)
    if not src.empty():
        raise SyntaxError(f"Unexpected token '{src.current()}' after expression")
    return expr
