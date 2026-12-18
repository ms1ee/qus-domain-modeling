"""Lexical analysis (tokenize) and syntax analysis (parse) for PyCombinator."""

import re

from src.buffer import Buffer
from src.expr import Literal, Name, CallExpr, LambdaExpr

DELIMITERS = ("(", ")", ",", ":")
KEYWORDS = {"lambda": "lambda", "fn": "lambda"}

_NAME_RE = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")
_NUMERAL_RE = re.compile(r"-?(?:\d+\.?\d*|\.\d+)")


def _is_digit(c):
    return "0" <= c <= "9"


def _is_numeral_start(s, i):
    n = len(s)
    c = s[i]
    if _is_digit(c):
        return True
    if c == "." and i + 1 < n and _is_digit(s[i + 1]):
        return True
    if c == "-" and i + 1 < n:
        nxt = s[i + 1]
        if _is_digit(nxt):
            return True
        if nxt == "." and i + 2 < n and _is_digit(s[i + 2]):
            return True
    return False


def _is_name_start(c):
    return ("a" <= c <= "z") or ("A" <= c <= "Z") or c == "_"


def _is_name_char(c):
    return _is_name_start(c) or _is_digit(c)


def tokenize(s):
    """Convert a string into a list of tokens.

    Numeral tokens are returned as Python int or float; every other token
    is returned as a str.
    """
    tokens = []
    i = 0
    n = len(s)
    while i < n:
        c = s[i]
        if c.isspace():
            i += 1
        elif _is_numeral_start(s, i):
            j = i
            if s[j] == "-":
                j += 1
            while j < n and (s[j].isalnum() or s[j] in "._"):
                j += 1
            text = s[i:j]
            if not _NUMERAL_RE.fullmatch(text):
                raise SyntaxError(f"'{text}' is not a numeral")
            if "." in text:
                tokens.append(float(text))
            else:
                tokens.append(int(text))
            i = j
        elif _is_name_start(c):
            j = i
            while j < n and _is_name_char(s[j]):
                j += 1
            text = s[i:j]
            tokens.append(KEYWORDS.get(text, text))
            i = j
        elif c in DELIMITERS:
            tokens.append(c)
            i += 1
        else:
            raise SyntaxError(f"'{c}' is not a token")
    return tokens


def next_token(src: Buffer):
    """Consume and return the next token of the buffer.

    Raises SyntaxError("Incomplete expression") if no tokens remain.
    """
    if not src.has_more():
        raise SyntaxError("Incomplete expression")
    return src.pop()


def _is_numeral(token):
    return isinstance(token, (int, float)) and not isinstance(token, bool)


def _is_name(token):
    return (
        isinstance(token, str)
        and token not in DELIMITERS
        and token != "lambda"
        and _NAME_RE.fullmatch(token) is not None
    )


def _read_params(src):
    """Read lambda parameters up to and including the ':' separator."""
    params = []
    if src.has_more() and src.current() == ":":
        src.pop()
        return params
    while True:
        token = next_token(src)
        if not _is_name(token):
            raise SyntaxError(f"Unexpected token '{token}' in parameter list")
        params.append(token)
        token = next_token(src)
        if token == ":":
            return params
        if token != ",":
            raise SyntaxError(f"Unexpected token '{token}' in parameter list")


def _read_call_args(src):
    """Read call arguments up to and including the closing ')'."""
    args = []
    if src.has_more() and src.current() == ")":
        src.pop()
        return args
    while True:
        args.append(read_expr(src))
        token = next_token(src)
        if token == ")":
            return args
        if token != ",":
            raise SyntaxError(f"Unexpected token '{token}' in argument list")


def read_expr(src: Buffer):
    """Parse one expression from the buffer."""
    token = next_token(src)
    if _is_numeral(token):
        expr = Literal(token)
    elif token == "(":
        expr = read_expr(src)
        closing = next_token(src)
        if closing != ")":
            raise SyntaxError(f"Unexpected token '{closing}', expected ')'")
    elif token == "lambda":
        params = _read_params(src)
        body = read_expr(src)
        return LambdaExpr(params, body)
    elif _is_name(token):
        expr = Name(token)
    else:
        raise SyntaxError(f"Unexpected token '{token}'")

    while src.has_more() and src.current() == "(":
        src.pop()
        expr = CallExpr(expr, _read_call_args(src))
    return expr


def read(s: str):
    """Tokenize the string and parse exactly one expression from it."""
    src = Buffer(tokenize(s))
    expr = read_expr(src)
    if src.has_more():
        raise SyntaxError(f"Unexpected token '{src.current()}'")
    return expr
