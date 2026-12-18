"""Lexical analysis (tokenize) and syntax analysis (parse) for PyCombinator."""

from src.buffer import Buffer
from src.expr import Literal, Name, CallExpr, LambdaExpr

DELIMITERS = ("(", ")", ",", ":")
KEYWORDS = ("lambda",)


def _is_identifier_start(c):
    return c == "_" or ("a" <= c <= "z") or ("A" <= c <= "Z")


def _is_identifier_part(c):
    return _is_identifier_start(c) or ("0" <= c <= "9")


def _is_digit(c):
    return "0" <= c <= "9"


def _parse_numeral(text):
    """Convert a numeral text into an int or float, or raise SyntaxError."""
    try:
        return int(text)
    except ValueError:
        pass
    try:
        return float(text)
    except ValueError:
        raise SyntaxError(f"'{text}' is not a numeral")


def tokenize(s):
    """Split the source string into tokens.

    Numeral tokens are returned as Python numbers; every other token as str.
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
        if _is_identifier_start(c):
            j = i + 1
            while j < n and _is_identifier_part(s[j]):
                j += 1
            tokens.append(s[i:j])
            i = j
            continue
        if _is_digit(c) or c == ".":
            j = i + 1
            while j < n and (_is_digit(s[j]) or s[j] == "." or s[j].isalpha()
                             or s[j] == "_"):
                j += 1
            text = s[i:j]
            tokens.append(_parse_numeral(text))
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


def _is_number(token):
    return isinstance(token, (int, float))


def _is_name(token):
    return (
        isinstance(token, str)
        and token not in DELIMITERS
        and token not in KEYWORDS
    )


def _parse_operands(src: Buffer):
    """Parse call arguments after '(' has been consumed, through the closing ')'."""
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
            raise SyntaxError(f"Expected ',' or ')' but found '{tok}'")


def _parse_lambda(src: Buffer):
    """Parse a lambda expression after the 'lambda' keyword has been consumed."""
    params = []
    if src.current() == ":":
        src.pop()
    else:
        while True:
            name = next_token(src)
            if not _is_name(name):
                raise SyntaxError(f"Invalid parameter '{name}'")
            if name in params:
                raise SyntaxError(f"Duplicate parameter '{name}'")
            params.append(name)
            sep = next_token(src)
            if sep == ":":
                break
            if sep != ",":
                raise SyntaxError(f"Expected ',' or ':' but found '{sep}'")
    body = _parse_expr(src)
    return LambdaExpr(params, body)


def _parse_expr(src: Buffer):
    """Parse one expression from the buffer."""
    tok = next_token(src)
    if _is_number(tok):
        expr = Literal(tok)
    elif tok == "(":
        expr = _parse_expr(src)
        closing = next_token(src)
        if closing != ")":
            raise SyntaxError(f"Expected ')' but found '{closing}'")
    elif tok == "lambda":
        return _parse_lambda(src)
    elif _is_name(tok):
        expr = Name(tok)
    else:
        raise SyntaxError(f"Unexpected token '{tok}'")

    while src.current() == "(":
        src.pop()
        operands = _parse_operands(src)
        expr = CallExpr(expr, operands)
    return expr


def read(s: str):
    """Tokenize the string and parse exactly one expression from it."""
    src = Buffer(tokenize(s))
    if not src.has_more():
        raise SyntaxError("Incomplete expression")
    expr = _parse_expr(src)
    if src.has_more():
        raise SyntaxError(f"Unexpected token '{src.current()}' after expression")
    return expr
