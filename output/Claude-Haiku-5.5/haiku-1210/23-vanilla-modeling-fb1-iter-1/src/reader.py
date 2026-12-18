"""Lexical and syntactic analysis for PyCombinator."""

from src.buffer import Buffer
from src.expr import Literal, Name, CallExpr, LambdaExpr

DELIMITERS = "(),:"
KEYWORD_LAMBDA = "lambda"


def _to_numeral(text):
    """Convert numeral text to a Python int or float, or raise SyntaxError."""
    if "_" in text:
        raise SyntaxError(f"'{text}' is not a numeral")
    try:
        return int(text)
    except ValueError:
        pass
    try:
        return float(text)
    except ValueError:
        raise SyntaxError(f"'{text}' is not a numeral")


def tokenize(s):
    """Split source text into tokens.

    Numerals become Python numbers; every other token becomes a str.
    """
    tokens = []
    i = 0
    n = len(s)
    while i < n:
        c = s[i]
        if c.isspace():
            i += 1
            continue
        if c in DELIMITERS:
            tokens.append(c)
            i += 1
            continue
        if c.isdigit() or c in "-.":
            start = i
            if c == "-":
                i += 1
            while i < n and (
                s[i].isalnum()
                or s[i] in "._"
                or (s[i] in "+-" and s[i - 1] in "eE")
            ):
                i += 1
            text = s[start:i]
            tokens.append(_to_numeral(text))
            continue
        if c.isalpha() or c == "_":
            start = i
            while i < n and (s[i].isalnum() or s[i] == "_"):
                i += 1
            tokens.append(s[start:i])
            continue
        raise SyntaxError(f"'{c}' is not a token")
    return tokens


def next_token(src):
    """Consume and return the next token of the buffer.

    Raises SyntaxError if the input ends before the expression is complete.
    """
    token = src.pop()
    if token is None:
        raise SyntaxError("Incomplete expression")
    return token


def _is_number(token):
    return isinstance(token, (int, float))


def _is_name(token):
    return (
        isinstance(token, str)
        and token not in ("(", ")", ",", ":", KEYWORD_LAMBDA)
    )


def _expect(src, expected):
    token = next_token(src)
    if token != expected:
        raise SyntaxError(f"Expected '{expected}' but got '{token}'")


def _read_operands(src):
    """Read call arguments; the opening '(' has already been consumed."""
    operands = []
    if src.current() == ")":
        src.pop()
        return operands
    while True:
        operands.append(read_expr(src))
        token = next_token(src)
        if token == ")":
            return operands
        if token != ",":
            raise SyntaxError(f"Expected ',' or ')' but got '{token}'")


def _read_lambda(src):
    """Read a lambda expression; the 'lambda' keyword has already been consumed."""
    parameters = []
    token = next_token(src)
    if token != ":":
        while True:
            if not _is_name(token):
                raise SyntaxError(f"'{token}' is not a valid parameter name")
            parameters.append(token)
            token = next_token(src)
            if token == ":":
                break
            if token != ",":
                raise SyntaxError(f"Expected ',' or ':' but got '{token}'")
            token = next_token(src)
    body = read_expr(src)
    return LambdaExpr(parameters, body)


def read_expr(src):
    """Parse one expression from the buffer."""
    token = next_token(src)
    if _is_number(token):
        expr = Literal(token)
    elif isinstance(token, str) and token == KEYWORD_LAMBDA:
        expr = _read_lambda(src)
    elif token == "(":
        expr = read_expr(src)
        _expect(src, ")")
    elif _is_name(token):
        expr = Name(token)
    else:
        raise SyntaxError(f"Unexpected token '{token}'")

    while src.current() == "(":
        src.pop()
        operands = _read_operands(src)
        expr = CallExpr(expr, operands)
    return expr


def read(s):
    """Tokenize the string and parse one expression from it."""
    src = Buffer(tokenize(s))
    return read_expr(src)
