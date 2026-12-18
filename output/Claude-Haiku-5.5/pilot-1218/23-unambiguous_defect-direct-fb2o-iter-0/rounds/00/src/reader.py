"""Lexical and syntactic analysis for PyCombinator.

Grammar (informal):

    expr     := primary ( '(' [ expr { ',' expr } ] ')' )*
    primary  := NUMBER | NAME | '(' expr ')' | lambda_expr
    lambda_expr := 'lambda' [ NAME { ',' NAME } ] ':' expr
"""

import string

from src.buffer import Buffer
from src.expr import CallExpr, LambdaExpr, Literal, Name

_DELIMITERS = ("(", ")", ",", ":")
_KEYWORD_LAMBDA = "lambda"
_DIGITS = "0123456789"
_LETTERS = string.ascii_letters
_WHITESPACE = " \t\n\r\f\v"


def _is_ident_start(c):
    return c in _LETTERS or c == "_"


def _is_ident_part(c):
    return c in _LETTERS or c in _DIGITS or c == "_"


def _is_numeral_part(c):
    return c in _LETTERS or c in _DIGITS or c == "."


def _parse_numeral(text):
    """Convert numeral text to a Python int or float, or raise SyntaxError."""
    try:
        return int(text)
    except ValueError:
        pass
    try:
        return float(text)
    except ValueError:
        raise SyntaxError(f"'{text}' is not a numeral") from None


def tokenize(s):
    """Split a string into tokens.

    Numeral tokens are returned as Python numbers; every other token is a str.
    """
    tokens = []
    i = 0
    n = len(s)
    while i < n:
        c = s[i]
        if c in _WHITESPACE:
            i += 1
            continue
        if c in _DELIMITERS:
            tokens.append(c)
            i += 1
            continue
        if _is_ident_start(c):
            j = i + 1
            while j < n and _is_ident_part(s[j]):
                j += 1
            tokens.append(s[i:j])
            i = j
            continue
        if c in _DIGITS or (c == "." and i + 1 < n and s[i + 1] in _DIGITS):
            j = i + 1
            while j < n:
                d = s[j]
                if _is_numeral_part(d):
                    j += 1
                elif d in "+-" and s[j - 1] in "eE":
                    j += 1
                else:
                    break
            tokens.append(_parse_numeral(s[i:j]))
            i = j
            continue
        raise SyntaxError(f"'{c}' is not a token")
    return tokens


def next_token(src: Buffer):
    """Consume and return the next token from the buffer.

    Raises SyntaxError("Incomplete expression") if no tokens remain.
    """
    token = src.pop()
    if token is None:
        raise SyntaxError("Incomplete expression")
    return token


def _expect(src, delimiter):
    token = next_token(src)
    if token != delimiter:
        raise SyntaxError(f"Expected '{delimiter}' but got '{token}'")


def _read_operands(src):
    """Read call operands; the opening '(' has already been consumed."""
    operands = []
    if src.current() == ")":
        src.pop()
        return operands
    while True:
        operands.append(_read_expr(src))
        token = next_token(src)
        if token == ",":
            continue
        if token == ")":
            return operands
        raise SyntaxError(f"Expected ',' or ')' but got '{token}'")


def _read_lambda(src):
    """Read a lambda expression; the 'lambda' keyword has already been consumed."""
    parameters = []
    if src.current() != ":":
        while True:
            token = next_token(src)
            if not (isinstance(token, str) and token not in _DELIMITERS
                    and token != _KEYWORD_LAMBDA):
                raise SyntaxError(f"Expected parameter name but got '{token}'")
            parameters.append(token)
            if src.current() == ",":
                src.pop()
                continue
            break
    _expect(src, ":")
    body = _read_expr(src)
    return LambdaExpr(parameters, body)


def _read_expr(src):
    token = next_token(src)
    if isinstance(token, str) and token == _KEYWORD_LAMBDA:
        expr = _read_lambda(src)
    elif isinstance(token, str) and token == "(":
        expr = _read_expr(src)
        _expect(src, ")")
    elif isinstance(token, str):
        if token in _DELIMITERS:
            raise SyntaxError(f"Unexpected token '{token}'")
        expr = Name(token)
    else:
        expr = Literal(token)

    # Postfix call expressions: primary(args)(args)...
    while src.current() == "(":
        src.pop()
        operands = _read_operands(src)
        expr = CallExpr(expr, operands)
    return expr


def read(s: str):
    """Tokenize the string and parse exactly one expression from it."""
    src = Buffer(tokenize(s))
    expr = _read_expr(src)
    if src.current() is not None:
        raise SyntaxError(f"Unexpected token '{src.current()}' after expression")
    return expr
