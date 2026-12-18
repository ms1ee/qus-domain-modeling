"""Lexical analysis (tokenize) and syntax analysis (parse) for PyCombinator."""

from src.buffer import Buffer
from src.expr import CallExpr, Expr, LambdaExpr, Literal, Name

WHITESPACE = " \t\n\r\f\v"
DELIMITERS = "(),:"
DIGITS = "0123456789"
LETTERS = "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ"
IDENT_START = LETTERS + "_"
IDENT_PART = IDENT_START + DIGITS
NUMERAL_PART = LETTERS + DIGITS + "."
KEYWORD_LAMBDA = "lambda"


def _skip_whitespace(src):
    while src.current() is not None and src.current() in WHITESPACE:
        src.pop()


def _parse_numeral(text):
    if all(ch in DIGITS for ch in text):
        return int(text)
    try:
        return float(text)
    except ValueError:
        raise SyntaxError(f"'{text}' is not a numeral")


def next_token(src: Buffer):
    """Read one token from a character Buffer.

    Numerals are returned as Python numbers, every other token as str.
    Returns None when the buffer is exhausted.
    """
    _skip_whitespace(src)
    c = src.current()
    if c is None:
        return None
    if c in DELIMITERS:
        return src.pop()
    nxt = src.peek()
    if c in DIGITS or (c == "." and nxt is not None and nxt in DIGITS):
        chars = []
        while src.current() is not None and src.current() in NUMERAL_PART:
            chars.append(src.pop())
        return _parse_numeral("".join(chars))
    if c in IDENT_START:
        chars = []
        while src.current() is not None and src.current() in IDENT_PART:
            chars.append(src.pop())
        return "".join(chars)
    raise SyntaxError(f"'{c}' is not a token")


def tokenize(s: str) -> list:
    """Convert a string into a list of tokens."""
    src = Buffer(s)
    tokens = []
    while True:
        tok = next_token(src)
        if tok is None:
            break
        tokens.append(tok)
    return tokens


def _is_name(tok):
    return isinstance(tok, str) and tok not in DELIMITERS and tok != KEYWORD_LAMBDA


def _expect(src, expected):
    cur = src.current()
    if cur is None:
        raise SyntaxError("Incomplete expression")
    if cur != expected:
        raise SyntaxError(f"Expected '{expected}' but got '{cur}'")
    src.pop()


def _parse_operands(src):
    """Parse call operands; the opening '(' has already been consumed."""
    operands = []
    if src.current() == ")":
        src.pop()
        return operands
    while True:
        operands.append(_parse_expr(src))
        cur = src.current()
        if cur is None:
            raise SyntaxError("Incomplete expression")
        if cur == ",":
            src.pop()
            continue
        if cur == ")":
            src.pop()
            return operands
        raise SyntaxError(f"Unexpected token '{cur}'")


def _parse_lambda(src):
    src.pop()  # 'lambda'
    params = []
    if src.current() is None:
        raise SyntaxError("Incomplete expression")
    if src.current() != ":":
        while True:
            tok = src.current()
            if tok is None:
                raise SyntaxError("Incomplete expression")
            if not _is_name(tok):
                raise SyntaxError(f"'{tok}' is not a valid parameter name")
            if tok in params:
                raise SyntaxError(f"Duplicate parameter '{tok}'")
            src.pop()
            params.append(tok)
            cur = src.current()
            if cur == ",":
                src.pop()
                continue
            break
    _expect(src, ":")
    body = _parse_expr(src)
    return LambdaExpr(params, body)


def _parse_atom(src):
    tok = src.current()
    if tok is None:
        raise SyntaxError("Incomplete expression")
    if isinstance(tok, (int, float)):
        src.pop()
        return Literal(tok)
    if tok == "(":
        src.pop()
        expr = _parse_expr(src)
        _expect(src, ")")
        return expr
    if _is_name(tok):
        src.pop()
        return Name(tok)
    raise SyntaxError(f"Unexpected token '{tok}'")


def _parse_expr(src):
    tok = src.current()
    if tok is None:
        raise SyntaxError("Incomplete expression")
    if tok == KEYWORD_LAMBDA:
        return _parse_lambda(src)
    expr = _parse_atom(src)
    while src.current() == "(":
        src.pop()
        operands = _parse_operands(src)
        expr = CallExpr(expr, operands)
    return expr


def read(s: str) -> Expr:
    """Tokenize the string and parse exactly one expression from it."""
    src = Buffer(tokenize(s))
    if not src.has_more():
        raise SyntaxError("Incomplete expression")
    expr = _parse_expr(src)
    if src.has_more():
        raise SyntaxError(f"Unexpected token '{src.current()}' after expression")
    return expr
