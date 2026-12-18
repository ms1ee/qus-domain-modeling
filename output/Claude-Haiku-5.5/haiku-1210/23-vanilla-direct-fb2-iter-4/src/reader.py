"""Lexical and syntax analysis for PyCombinator."""

import re

from src.buffer import Buffer
from src.expr import CallExpr, LambdaExpr, Literal, Name

_DELIMITERS = ("(", ")", ",", ":")
_KEYWORDS = ("lambda",)
_NUMERAL_PATTERN = re.compile(r"-?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?")


def _is_digit(c):
    return "0" <= c <= "9"


def _is_numeral_start(s, i):
    c = s[i]
    if _is_digit(c):
        return True
    if c in "-.":
        if i + 1 < len(s):
            nxt = s[i + 1]
            return _is_digit(nxt) or nxt == "."
    return False


def _is_name_start(c):
    return c == "_" or c.isalpha()


def _is_name_char(c):
    return c == "_" or c.isalnum()


def _parse_numeral(text):
    if _NUMERAL_PATTERN.fullmatch(text) is None:
        raise SyntaxError("'%s' is not a numeral" % text)
    if any(ch in text for ch in ".eE"):
        return float(text)
    return int(text)


def tokenize(s):
    """Split a string into tokens.

    Numeral tokens are returned as Python numbers; every other token is a str.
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
        if _is_name_start(c):
            j = i + 1
            while j < n and _is_name_char(s[j]):
                j += 1
            tokens.append(s[i:j])
            i = j
            continue
        if _is_numeral_start(s, i):
            j = i + 1
            while j < n:
                d = s[j]
                if d.isalnum() or d in "._":
                    j += 1
                elif d in "+-" and s[j - 1] in "eE":
                    j += 1
                else:
                    break
            tokens.append(_parse_numeral(s[i:j]))
            i = j
            continue
        raise SyntaxError("'%s' is not a token" % c)
    return tokens


def next_token(src):
    """Consume and return the next token of the buffer."""
    if src.exhausted():
        raise SyntaxError("Incomplete expression")
    return src.pop()


def _is_numeral(token):
    return isinstance(token, (int, float))


def _is_name(token):
    return (
        isinstance(token, str)
        and token not in _DELIMITERS
        and token not in _KEYWORDS
    )


def _read_operands(src):
    """Read call operands after an opening parenthesis has been consumed."""
    operands = []
    if src.current() == ")":
        src.pop()
        return operands
    while True:
        operands.append(_read_expr(src))
        token = next_token(src)
        if token == ")":
            return operands
        if token != ",":
            raise SyntaxError("Unexpected token '%s' in call" % (token,))


def _read_lambda(src):
    """Read a lambda expression after the 'lambda' keyword has been consumed."""
    parameters = []
    token = next_token(src)
    if token == ":":
        return LambdaExpr(parameters, _read_expr(src))
    while True:
        if not _is_name(token):
            raise SyntaxError(
                "Unexpected token '%s' in lambda parameters" % (token,)
            )
        if token in parameters:
            raise SyntaxError("Duplicate lambda parameter '%s'" % (token,))
        parameters.append(token)
        token = next_token(src)
        if token == ":":
            break
        if token != ",":
            raise SyntaxError(
                "Unexpected token '%s' in lambda parameters" % (token,)
            )
        token = next_token(src)
    return LambdaExpr(parameters, _read_expr(src))


def _read_expr(src):
    token = next_token(src)
    if _is_numeral(token):
        expr = Literal(token)
    elif token == "lambda":
        expr = _read_lambda(src)
    elif token == "(":
        expr = _read_expr(src)
        closing = next_token(src)
        if closing != ")":
            raise SyntaxError(
                "Unexpected token '%s', expected ')'" % (closing,)
            )
    elif _is_name(token):
        expr = Name(token)
    else:
        raise SyntaxError("Unexpected token '%s'" % (token,))

    while src.current() == "(":
        src.pop()
        expr = CallExpr(expr, _read_operands(src))
    return expr


def read(s):
    """Tokenize the string and parse exactly one expression from it."""
    src = Buffer(tokenize(s))
    expr = _read_expr(src)
    if not src.exhausted():
        raise SyntaxError("Unexpected token '%s'" % (src.current(),))
    return expr
