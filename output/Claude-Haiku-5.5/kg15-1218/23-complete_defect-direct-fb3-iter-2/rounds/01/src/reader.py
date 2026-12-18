"""Lexical analysis (tokenize) and syntactic analysis (parse) for PyCombinator."""

import re
import string

from src.buffer import Buffer
from src.expr import Literal, Name, CallExpr, LambdaExpr

_PUNCTUATION = ("(", ")", ",", ":")
_KEYWORDS = ("lambda",)
_LETTERS = frozenset(string.ascii_letters + "_")
_DIGITS = frozenset(string.digits)
_WORD_CHARS = _LETTERS | _DIGITS
_NUMERAL_CHARS = _WORD_CHARS | frozenset(".")
_NUMERAL_START = _DIGITS | frozenset(".")
_SIGN_CHARS = frozenset("+-")
_EXP_CHARS = frozenset("eE")

_INT_RE = re.compile(r"[+-]?[0-9]+")
_NUM_RE = re.compile(r"[+-]?(?:[0-9]+\.?[0-9]*|\.[0-9]+)(?:[eE][+-]?[0-9]+)?")


def _convert_numeral(text):
    """Convert numeral text to an int or float, or raise SyntaxError."""
    if _INT_RE.fullmatch(text):
        return int(text)
    if _NUM_RE.fullmatch(text):
        return float(text)
    raise SyntaxError(f"'{text}' is not a numeral")


def tokenize(s):
    """Split a string into tokens.

    Numeral tokens are returned as Python int/float; every other token is a str.
    Raises SyntaxError for characters or numerals that are not valid.
    """
    tokens = []
    i = 0
    n = len(s)
    while i < n:
        c = s[i]
        if c in " \t\r\n\f\v":
            i += 1
        elif c in _PUNCTUATION:
            tokens.append(c)
            i += 1
        elif c in _LETTERS:
            j = i
            while j < n and s[j] in _WORD_CHARS:
                j += 1
            tokens.append(s[i:j])
            i = j
        elif c in _NUMERAL_START or (
            c in _SIGN_CHARS and i + 1 < n and s[i + 1] in _NUMERAL_START
        ):
            j = i
            if s[j] in _SIGN_CHARS:
                j += 1
            while j < n:
                ch = s[j]
                if ch in _NUMERAL_CHARS:
                    j += 1
                elif (
                    ch in _SIGN_CHARS
                    and s[j - 1] in _EXP_CHARS
                    and j + 1 < n
                    and s[j + 1] in _DIGITS
                ):
                    j += 1
                else:
                    break
            tokens.append(_convert_numeral(s[i:j]))
            i = j
        else:
            raise SyntaxError(f"'{c}' is not a token")
    return tokens


def next_token(src: Buffer):
    """Consume and return the next token from the buffer.

    Raises SyntaxError("Incomplete expression") if the input has ended.
    """
    if not src.has_more():
        raise SyntaxError("Incomplete expression")
    return src.pop()


def _is_identifier(tok):
    return (
        isinstance(tok, str)
        and tok not in _PUNCTUATION
        and tok not in _KEYWORDS
        and tok[:1] in _LETTERS
    )


def _is_symbol(tok, symbol):
    return isinstance(tok, str) and tok == symbol


def _expect(src, symbol):
    tok = next_token(src)
    if not _is_symbol(tok, symbol):
        raise SyntaxError(f"Unexpected token '{tok}', expected '{symbol}'")


def _parse_lambda(src):
    """Parse the remainder of a lambda expression after the 'lambda' keyword."""
    parameters = []
    if _is_symbol(src.current(), ":"):
        src.pop()
    else:
        while True:
            tok = next_token(src)
            if not _is_identifier(tok):
                raise SyntaxError(f"'{tok}' is not a valid parameter name")
            parameters.append(tok)
            sep = next_token(src)
            if _is_symbol(sep, ":"):
                break
            if not _is_symbol(sep, ","):
                raise SyntaxError(f"Unexpected token '{sep}' in parameter list")
    body = _parse_expr(src)
    return LambdaExpr(parameters, body)


def _parse_call_suffix(src, expr):
    """Parse any number of call suffixes applied to expr."""
    while src.has_more() and _is_symbol(src.current(), "("):
        src.pop()
        operands = []
        if not _is_symbol(src.current(), ")"):
            while True:
                operands.append(_parse_expr(src))
                if _is_symbol(src.current(), ","):
                    src.pop()
                    continue
                break
        _expect(src, ")")
        expr = CallExpr(expr, operands)
    return expr


def _parse_expr(src):
    """Parse one expression from the buffer."""
    tok = next_token(src)
    if _is_symbol(tok, "lambda"):
        return _parse_lambda(src)
    if not isinstance(tok, str):
        expr = Literal(tok)
    elif tok == "(":
        expr = _parse_expr(src)
        _expect(src, ")")
    elif _is_identifier(tok):
        expr = Name(tok)
    else:
        raise SyntaxError(f"Unexpected token '{tok}'")
    return _parse_call_suffix(src, expr)


def read(s: str):
    """Tokenize the string and parse exactly one expression from it."""
    src = Buffer(tokenize(s))
    expr = _parse_expr(src)
    if src.has_more():
        raise SyntaxError(f"Unexpected token '{src.current()}'")
    return expr
