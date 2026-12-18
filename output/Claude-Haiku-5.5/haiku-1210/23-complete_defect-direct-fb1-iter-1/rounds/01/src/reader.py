"""Lexical and syntactic analysis for PyCombinator."""

from src.buffer import Buffer
from src.expr import Expr, Literal, Name, CallExpr, LambdaExpr

DIGITS = "0123456789"
PUNCTUATION = "(),:"


def _is_ascii_alnum(c):
    return c.isascii() and c.isalnum()


def tokenize(s):
    """Convert a string into tokens.

    Numeral tokens are returned as Python numbers; every other token is a str.
    """
    tokens = []
    i = 0
    n = len(s)
    while i < n:
        c = s[i]
        if c.isspace():
            i += 1
        elif c in PUNCTUATION:
            tokens.append(c)
            i += 1
        elif c in DIGITS:
            j = i
            while j < n:
                d = s[j]
                if _is_ascii_alnum(d) or d == '.':
                    j += 1
                elif d in '+-' and j - 1 > i and s[j - 1] in 'eE':
                    j += 1
                else:
                    break
            text = s[i:j]
            try:
                value = int(text)
            except ValueError:
                try:
                    value = float(text)
                except ValueError:
                    raise SyntaxError(f"'{text}' is not a numeral") from None
            tokens.append(value)
            i = j
        elif c.isalpha() or c == '_':
            j = i
            while j < n and (s[j].isalnum() or s[j] == '_'):
                j += 1
            tokens.append(s[i:j])
            i = j
        else:
            raise SyntaxError(f"'{c}' is not a token")
    return tokens


def next_token(src: Buffer):
    """Consume and return the next token; raise if the input has ended."""
    token = src.pop()
    if token is None:
        raise SyntaxError("Incomplete expression")
    return token


def _is_name(token):
    return (isinstance(token, str)
            and token != 'lambda'
            and len(token) > 0
            and (token[0].isalpha() or token[0] == '_'))


def _is_number(token):
    return isinstance(token, (int, float)) and not isinstance(token, bool)


def _expect(src: Buffer, expected):
    token = next_token(src)
    if token != expected:
        raise SyntaxError(f"Expected '{expected}' but got '{token}'")
    return token


def _read_expr(src: Buffer) -> Expr:
    token = next_token(src)

    if token == 'lambda' and isinstance(token, str):
        parameters = []
        if src.current() != ':':
            while True:
                param = next_token(src)
                if not _is_name(param):
                    raise SyntaxError(f"Expected parameter name but got '{param}'")
                parameters.append(param)
                if src.current() == ',':
                    next_token(src)
                    continue
                break
        _expect(src, ':')
        body = _read_expr(src)
        return LambdaExpr(parameters, body)

    if _is_number(token):
        expr = Literal(token)
    elif token == '(':
        expr = _read_expr(src)
        _expect(src, ')')
    elif _is_name(token):
        expr = Name(token)
    else:
        raise SyntaxError(f"Unexpected token '{token}'")

    while src.current() == '(' and isinstance(src.current(), str):
        next_token(src)
        operands = []
        if src.current() != ')':
            while True:
                operands.append(_read_expr(src))
                if src.current() == ',':
                    next_token(src)
                    continue
                break
        _expect(src, ')')
        expr = CallExpr(expr, operands)
    return expr


def read(s: str) -> Expr:
    """Tokenize the string and parse exactly one expression."""
    src = Buffer(tokenize(s))
    if src.current() is None:
        raise SyntaxError("Incomplete expression")
    expr = _read_expr(src)
    if src.current() is not None:
        raise SyntaxError(f"Unexpected token '{src.current()}'")
    return expr
