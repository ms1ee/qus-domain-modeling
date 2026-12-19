"""Lexical analysis (tokenize) and syntax analysis (parse) for PyCombinator.

Grammar:
    expr      := primary ( '(' [ expr (',' expr)* ] ')' )*
    primary   := NUMBER | NAME | lambda_expr | '(' expr ')'
    lambda_expr := 'lambda' [ NAME (',' NAME)* ] ':' expr
"""
import re

from src.buffer import Buffer
from src.expr import Literal, Name, CallExpr, LambdaExpr

DELIMITERS = ("(", ")", ",", ":")
KEYWORDS = ("lambda",)

_INT_RE = re.compile(r"[+-]?[0-9]+")
_FLOAT_RE = re.compile(
    r"[+-]?(?:[0-9]+\.[0-9]*|\.[0-9]+|[0-9]+)(?:[eE][+-]?[0-9]+)?"
)
_IDENT_RE = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")


def _is_digit(c):
    return "0" <= c <= "9"


def _is_ident_start(c):
    return ("a" <= c <= "z") or ("A" <= c <= "Z") or c == "_"


def _is_ident_part(c):
    return _is_ident_start(c) or _is_digit(c)


def _starts_numeral(s, i):
    """Return True if a numeral begins at position i."""
    n = len(s)
    c = s[i]
    if _is_digit(c):
        return True
    if c == "." and i + 1 < n and _is_digit(s[i + 1]):
        return True
    if c in "+-" and i + 1 < n:
        nxt = s[i + 1]
        if _is_digit(nxt):
            return True
        if nxt == "." and i + 2 < n and _is_digit(s[i + 2]):
            return True
    return False


def _to_number(text):
    """Convert numeral text to a Python int or float, or raise SyntaxError."""
    if _INT_RE.fullmatch(text):
        return int(text)
    if _FLOAT_RE.fullmatch(text):
        return float(text)
    raise SyntaxError(f"'{text}' is not a numeral")


def tokenize(s):
    """Split the string into tokens.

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
        if c in DELIMITERS:
            tokens.append(c)
            i += 1
            continue
        if _starts_numeral(s, i):
            j = i + 1
            while j < n:
                cj = s[j]
                if cj in "eE" and j + 1 < n and s[j + 1] in "+-":
                    j += 2
                elif _is_ident_part(cj) or cj == ".":
                    j += 1
                else:
                    break
            tokens.append(_to_number(s[i:j]))
            i = j
            continue
        if _is_ident_start(c):
            j = i
            while j < n and _is_ident_part(s[j]):
                j += 1
            tokens.append(s[i:j])
            i = j
            continue
        raise SyntaxError(f"'{c}' is not a token")
    return tokens


def next_token(src):
    """Consume and return the next token of the buffer.

    Raises SyntaxError("Incomplete expression") if no tokens remain.
    """
    if src.current() is None:
        raise SyntaxError("Incomplete expression")
    return src.pop()


def _is_name(token):
    return (
        isinstance(token, str)
        and token not in DELIMITERS
        and token not in KEYWORDS
        and _IDENT_RE.fullmatch(token) is not None
    )


def _read_expr(src):
    expr = _read_primary(src)
    while src.current() == "(":
        next_token(src)  # consume '('
        expr = CallExpr(expr, _read_operands(src))
    return expr


def _read_operands(src):
    """Read call operands up to and including the closing ')'."""
    operands = []
    if src.current() == ")":
        next_token(src)
        return operands
    while True:
        operands.append(_read_expr(src))
        token = next_token(src)
        if token == ")":
            return operands
        if token != ",":
            raise SyntaxError(
                f"Expected ',' or ')' in call arguments but got '{token}'"
            )


def _read_lambda(src):
    params = []
    if src.current() == ":":
        next_token(src)
    else:
        while True:
            token = next_token(src)
            if not _is_name(token):
                raise SyntaxError(f"'{token}' is not a parameter name")
            params.append(token)
            separator = next_token(src)
            if separator == ":":
                break
            if separator != ",":
                raise SyntaxError(
                    f"Expected ',' or ':' in lambda parameters but got '{separator}'"
                )
    body = _read_expr(src)
    return LambdaExpr(params, body)


def _read_primary(src):
    token = next_token(src)
    if isinstance(token, (int, float)):
        return Literal(token)
    if token == "(":
        expr = _read_expr(src)
        closing = next_token(src)
        if closing != ")":
            raise SyntaxError(f"Expected ')' but got '{closing}'")
        return expr
    if token == "lambda":
        return _read_lambda(src)
    if _is_name(token):
        return Name(token)
    raise SyntaxError(f"Unexpected '{token}'")


def read(s):
    """Tokenize the string and parse exactly one expression from it."""
    src = Buffer(tokenize(s))
    expr = _read_expr(src)
    if src.current() is not None:
        raise SyntaxError(f"Unexpected '{src.current()}' after expression")
    return expr
