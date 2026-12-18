"""Lexical analysis and syntax analysis for PyCombinator."""

from src.buffer import Buffer
from src.expr import Literal, Name, CallExpr, LambdaExpr

DELIMITERS = ("(", ")", ",", ":")
KEYWORD_LAMBDA = "lambda"
NUMERAL_START = "0123456789."
DIGITS_AND_DOT = "0123456789."


def _is_ident_start(ch):
    return ch.isascii() and (ch.isalpha() or ch == "_")


def _is_ident_part(ch):
    return ch.isascii() and (ch.isalnum() or ch == "_")


def next_token(src: Buffer):
    """Read the next token from the buffer.

    Returns a Python number for numeral tokens, a str for every other token,
    or None when the buffer is exhausted.
    """
    while src.current() is not None and src.current().isspace():
        src.pop()

    ch = src.current()
    if ch is None:
        return None

    if ch in DELIMITERS:
        src.pop()
        return ch

    if ch in NUMERAL_START:
        text = ""
        while True:
            c = src.current()
            if c is None or not (c in DIGITS_AND_DOT or (c.isascii() and c.isalnum())):
                break
            text += src.pop()
        try:
            return int(text)
        except ValueError:
            pass
        try:
            return float(text)
        except ValueError:
            raise SyntaxError(f"'{text}' is not a numeral") from None

    if _is_ident_start(ch):
        text = ""
        while True:
            c = src.current()
            if c is None or not _is_ident_part(c):
                break
            text += src.pop()
        return text

    raise SyntaxError(f"'{ch}' is not a token")


def tokenize(s: str) -> list:
    """Convert a string into a list of tokens."""
    src = Buffer(s)
    tokens = []
    while True:
        token = next_token(src)
        if token is None:
            break
        tokens.append(token)
    return tokens


class _TokenStream:
    """Sequential access to a list of tokens for the parser."""

    def __init__(self, tokens):
        self.tokens = tokens
        self.index = 0

    def has_next(self):
        return self.index < len(self.tokens)

    def peek(self):
        if not self.has_next():
            raise SyntaxError("Incomplete expression")
        return self.tokens[self.index]

    def next(self):
        tok = self.peek()
        self.index += 1
        return tok


def _is_number(tok):
    return isinstance(tok, (int, float)) and not isinstance(tok, bool)


def _is_name(tok):
    return (
        isinstance(tok, str)
        and tok not in DELIMITERS
        and tok != KEYWORD_LAMBDA
        and tok.isidentifier()
    )


def _expect(ts, expected):
    tok = ts.next()
    if tok != expected:
        raise SyntaxError(f"Expected '{expected}' but got '{tok}'")


def _parse_expr(ts):
    tok = ts.peek()
    if tok == KEYWORD_LAMBDA:
        return _parse_lambda(ts)
    return _parse_call(ts)


def _parse_lambda(ts):
    ts.next()  # consume 'lambda'
    params = []
    if ts.peek() != ":":
        while True:
            tok = ts.next()
            if not _is_name(tok):
                raise SyntaxError(f"Invalid parameter '{tok}'")
            params.append(tok)
            if ts.peek() == ",":
                ts.next()
                continue
            break
    _expect(ts, ":")
    body = _parse_expr(ts)
    return LambdaExpr(params, body)


def _parse_call(ts):
    expr = _parse_primary(ts)
    while ts.has_next() and ts.peek() == "(":
        ts.next()
        operands = []
        if ts.peek() != ")":
            while True:
                operands.append(_parse_expr(ts))
                if ts.peek() == ",":
                    ts.next()
                    continue
                break
        _expect(ts, ")")
        expr = CallExpr(expr, operands)
    return expr


def _parse_primary(ts):
    tok = ts.next()
    if _is_number(tok):
        return Literal(tok)
    if tok == "(":
        expr = _parse_expr(ts)
        _expect(ts, ")")
        return expr
    if _is_name(tok):
        return Name(tok)
    raise SyntaxError(f"Unexpected token '{tok}'")


def read(s: str):
    """Tokenize the string and parse exactly one expression from it."""
    stream = _TokenStream(tokenize(s))
    expr = _parse_expr(stream)
    if stream.has_next():
        raise SyntaxError(f"Unexpected token '{stream.next()}'")
    return expr
