"""Lexical analysis (tokenize) and syntax analysis (parsing) for PyCombinator."""

from src.buffer import Buffer
from src.expr import Literal, Name, CallExpr, LambdaExpr

DIGITS = "0123456789"
DELIMITERS = "(),:"
KEYWORDS = {"lambda"}


def _to_numeral(text):
    """Convert numeral text into an int or float, or raise SyntaxError."""
    try:
        return int(text)
    except ValueError:
        pass
    try:
        return float(text)
    except ValueError:
        raise SyntaxError(f"'{text}' is not a numeral")


def _allows_sign(tokens):
    """A '-' directly before a numeral is a sign only where a value may start."""
    prev = tokens[-1] if tokens else None
    if prev is None:
        return True
    return isinstance(prev, str) and prev in ("(", ",", ":", "lambda")


def tokenize(s):
    """Split the input string into tokens.

    Numeral tokens are returned as Python numbers; every other token is a str.
    Numerals may carry a leading '-' sign where a value can begin.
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
        elif c == "-" and i + 1 < n and (s[i + 1] in DIGITS or s[i + 1] == ".") \
                and _allows_sign(tokens):
            j = i + 1
            while j < n and (s[j].isalnum() or s[j] == "."):
                j += 1
            tokens.append(_to_numeral(s[i:j]))
            i = j
        elif c in DIGITS or c == ".":
            j = i
            while j < n and (s[j].isalnum() or s[j] == "."):
                j += 1
            tokens.append(_to_numeral(s[i:j]))
            i = j
        elif c.isalpha() or c == "_":
            j = i
            while j < n and (s[j].isalnum() or s[j] == "_"):
                j += 1
            tokens.append(s[i:j])
            i = j
        else:
            raise SyntaxError(f"'{c}' is not a token")
    return tokens


def _is_name(tok):
    return isinstance(tok, str) and tok.isidentifier() and tok not in KEYWORDS


def _expect(src, ch):
    tok = src.current()
    if tok is None:
        raise SyntaxError("Incomplete expression")
    if tok != ch:
        raise SyntaxError(f"Expected '{ch}' but found '{tok}'")
    src.pop()


def _parse_operands(src):
    """Parse call operands; the opening parenthesis has already been consumed."""
    operands = []
    if src.current() == ")":
        src.pop()
        return operands
    while True:
        operands.append(next_token(src))
        tok = src.current()
        if tok is None:
            raise SyntaxError("Incomplete expression")
        if tok == ",":
            src.pop()
            continue
        if tok == ")":
            src.pop()
            return operands
        raise SyntaxError(f"Expected ',' or ')' but found '{tok}'")


def _parse_lambda(src):
    """Parse a lambda expression; the 'lambda' keyword has already been consumed."""
    params = []
    if src.current() != ":":
        while True:
            tok = src.current()
            if tok is None:
                raise SyntaxError("Incomplete expression")
            if not _is_name(tok):
                raise SyntaxError(f"'{tok}' is not a parameter name")
            if tok in params:
                raise SyntaxError(f"Duplicate parameter '{tok}'")
            params.append(tok)
            src.pop()
            if src.current() == ",":
                src.pop()
                continue
            break
    _expect(src, ":")
    body = next_token(src)
    return LambdaExpr(params, body)


def next_token(src):
    """Parse one expression from the token buffer and return its AST."""
    tok = src.current()
    if tok is None:
        raise SyntaxError("Incomplete expression")

    if isinstance(tok, (int, float)):
        src.pop()
        expr = Literal(tok)
    elif tok == "lambda":
        src.pop()
        return _parse_lambda(src)
    elif _is_name(tok):
        src.pop()
        expr = Name(tok)
    elif tok == "(":
        src.pop()
        expr = next_token(src)
        _expect(src, ")")
    else:
        raise SyntaxError(f"Unexpected token '{tok}'")

    while src.current() == "(":
        src.pop()
        operands = _parse_operands(src)
        expr = CallExpr(expr, operands)
    return expr


def read(s):
    """Tokenize the string and parse exactly one expression from it."""
    buf = Buffer(tokenize(s))
    expr = next_token(buf)
    leftover = buf.current()
    if leftover is not None:
        raise SyntaxError(f"Unexpected token '{leftover}'")
    return expr
