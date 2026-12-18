"""Lexical analysis (tokenize) and syntax analysis (parse) for PyCombinator."""

from src.buffer import Buffer
from src.expr import Literal, Name, CallExpr, LambdaExpr

DELIMITERS = ("(", ")", ",", ":")
KEYWORDS = ("lambda",)
RESERVED = DELIMITERS + KEYWORDS

SYMBOL_CHARS = "+-*/%<>="

_DIGITS = "0123456789"
_ALNUM = "0123456789abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ"


def _parse_numeral(text):
    """Convert numeral text to a Python int or float, or raise SyntaxError."""
    try:
        return int(text)
    except ValueError:
        pass
    try:
        return float(text)
    except ValueError:
        raise SyntaxError(f"'{text}' is not a numeral")


def tokenize(s):
    """Split the string s into tokens.

    Numeral tokens are Python numbers (optionally signed); every other token is a str.
    Operator symbols such as '+', '-', '*', '/' are str tokens that act as names.
    Whitespace is skipped.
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

        sign_len = 1 if c in "+-" else 0
        k = i + sign_len
        is_numeral = k < n and (
            s[k] in _DIGITS or (s[k] == "." and k + 1 < n and s[k + 1] in _DIGITS)
        )
        if is_numeral:
            j = k
            while j < n:
                d = s[j]
                if d in _ALNUM or d == ".":
                    j += 1
                elif d in "+-" and j > k and s[j - 1] in "eE":
                    j += 1
                else:
                    break
            tokens.append(_parse_numeral(s[i:j]))
            i = j
            continue

        if c in SYMBOL_CHARS:
            j = i
            while j < n and s[j] in SYMBOL_CHARS:
                j += 1
            tokens.append(s[i:j])
            i = j
            continue

        if c == "_" or c.isalpha():
            j = i
            while j < n and (s[j].isalnum() or s[j] == "_"):
                j += 1
            tokens.append(s[i:j])
            i = j
            continue
        raise SyntaxError(f"'{c}' is not a token")
    return tokens


def next_token(src: Buffer):
    """Consume and return the next token of src.

    Raises SyntaxError("Incomplete expression") if no tokens remain.
    """
    if not src.has_more():
        raise SyntaxError("Incomplete expression")
    return src.pop()


def _is_numeral(tok):
    return isinstance(tok, (int, float)) and not isinstance(tok, bool)


def _is_identifier(tok):
    return isinstance(tok, str) and tok not in RESERVED


def _expect(src, expected):
    tok = next_token(src)
    if tok != expected:
        raise SyntaxError(f"Expected '{expected}' but got '{tok}'")


def _parse_lambda(src):
    """Parse the rest of a lambda expression after the 'lambda' keyword."""
    params = []
    if src.current() == ":":
        src.pop()
    else:
        while True:
            tok = next_token(src)
            if not _is_identifier(tok):
                raise SyntaxError(f"'{tok}' is not a valid parameter name")
            params.append(tok)
            nxt = next_token(src)
            if nxt == ",":
                continue
            if nxt == ":":
                break
            raise SyntaxError(f"Unexpected token '{nxt}' in parameter list")
    body = parse_expr(src)
    return LambdaExpr(params, body)


def _parse_operands(src):
    """Parse call operands after the opening parenthesis, through the closing one."""
    operands = []
    if src.current() == ")":
        src.pop()
        return operands
    while True:
        operands.append(parse_expr(src))
        nxt = next_token(src)
        if nxt == ")":
            return operands
        if nxt == ",":
            continue
        raise SyntaxError(f"Unexpected token '{nxt}' in argument list")


def parse_expr(src: Buffer):
    """Parse one expression from the buffer src, consuming its tokens."""
    tok = next_token(src)
    if _is_numeral(tok):
        expr = Literal(tok)
    elif tok == "lambda":
        return _parse_lambda(src)
    elif tok == "(":
        expr = parse_expr(src)
        _expect(src, ")")
    elif _is_identifier(tok):
        expr = Name(tok)
    else:
        raise SyntaxError(f"Unexpected token '{tok}'")

    while src.current() == "(":
        src.pop()
        operands = _parse_operands(src)
        expr = CallExpr(expr, operands)
    return expr


def read(s: str):
    """Tokenize s and parse one expression from it."""
    src = Buffer(tokenize(s))
    return parse_expr(src)
