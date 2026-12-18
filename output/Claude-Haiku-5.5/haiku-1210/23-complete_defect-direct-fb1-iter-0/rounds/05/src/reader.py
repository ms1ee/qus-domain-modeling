"""Lexical and syntax analysis for PyCombinator.

Grammar:
    expr      := primary ( '(' [ expr ( ',' expr )* ] ')' )*
    primary   := NUMBER
               | NAME
               | 'lambda' [ NAME ( ',' NAME )* ] ':' expr
               | '(' expr ')'
"""

from src.buffer import Buffer
from src.expr import Literal, Name, CallExpr, LambdaExpr

DIGITS = "0123456789"
DELIMITERS = "(),:"


def _is_numeral_start(s, i):
    c = s[i]
    if c in DIGITS:
        return True
    return c == "." and i + 1 < len(s) and s[i + 1] in DIGITS


def _is_identifier_start(c):
    return c.isalpha() or c == "_"


def _is_identifier_part(c):
    return c.isalnum() or c == "_"


def _parse_numeral(text):
    if "_" in text:
        raise SyntaxError(f"'{text}' is not a numeral")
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

    Numeral tokens are returned as Python int/float; every other token is a str.
    Whitespace is discarded.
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
        elif _is_numeral_start(s, i):
            j = i
            while j < n and (s[j].isalnum() or s[j] in "._"):
                j += 1
            text = s[i:j]
            tokens.append(_parse_numeral(text))
            i = j
        elif _is_identifier_start(c):
            j = i
            while j < n and _is_identifier_part(s[j]):
                j += 1
            tokens.append(s[i:j])
            i = j
        else:
            raise SyntaxError(f"'{c}' is not a token")
    return tokens


def next_token(src: Buffer):
    """Consume and return the next token of the buffer.

    Raises SyntaxError("Incomplete expression") when the buffer is exhausted.
    """
    return src.pop()


def _expect(src, expected):
    token = next_token(src)
    if token != expected:
        raise SyntaxError(f"Expected '{expected}' but got '{token}'")


def _is_number_token(token):
    return isinstance(token, (int, float))


def _expect_parameter(src):
    token = next_token(src)
    if not isinstance(token, str) or token == "lambda" or not token.isidentifier():
        raise SyntaxError(f"Expected a parameter name but got '{token}'")
    return token


def _parse_primary(src):
    token = next_token(src)
    if _is_number_token(token):
        return Literal(token)
    if token == "(":
        expr = _parse_expr(src)
        _expect(src, ")")
        return expr
    if token == "lambda":
        parameters = []
        if src.current() != ":":
            while True:
                parameters.append(_expect_parameter(src))
                if src.current() == ",":
                    next_token(src)
                    continue
                break
        _expect(src, ":")
        body = _parse_expr(src)
        return LambdaExpr(parameters, body)
    if isinstance(token, str) and token.isidentifier():
        return Name(token)
    raise SyntaxError(f"Unexpected token '{token}'")


def _parse_expr(src):
    expr = _parse_primary(src)
    while src.current() == "(":
        next_token(src)
        operands = []
        if src.current() != ")":
            operands.append(_parse_expr(src))
            while src.current() == ",":
                next_token(src)
                operands.append(_parse_expr(src))
        _expect(src, ")")
        expr = CallExpr(expr, operands)
    return expr


def read(s: str):
    """Tokenize the string and parse one expression from its beginning.

    Any tokens after the first complete expression are ignored.
    """
    src = Buffer(tokenize(s))
    if not src.has_more():
        raise SyntaxError("Incomplete expression")
    return _parse_expr(src)


def read_strict(s: str):
    """Like read, but raises SyntaxError if extra tokens follow the expression."""
    src = Buffer(tokenize(s))
    if not src.has_more():
        raise SyntaxError("Incomplete expression")
    expr = _parse_expr(src)
    if src.has_more():
        raise SyntaxError(f"Unexpected token '{src.current()}'")
    return expr
