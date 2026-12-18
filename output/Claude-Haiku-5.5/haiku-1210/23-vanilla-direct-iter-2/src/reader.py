"""Lexical analyzer (tokenizer) and syntax analyzer (parser) for PyCombinator."""

import re
import string

from src.buffer import Buffer
from src.expr import Literal, Name, CallExpr, LambdaExpr

DELIMITERS = ("(", ")", ",", ":")
KEYWORDS = ("lambda",)
DIGITS = "0123456789"
IDENT_START = string.ascii_letters + "_"
IDENT_CHARS = IDENT_START + DIGITS
NUMERAL_PATTERN = re.compile(r"-?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)")


def _lex_error(message, source, position):
    """Build a SyntaxError carrying location information."""
    err = SyntaxError(message)
    err.text = source
    err.offset = position + 1
    return err


def _is_numeral_start(src):
    c = src.current()
    nxt = src.peek()
    if c in DIGITS:
        return True
    if c == ".":
        return nxt is not None and nxt in DIGITS
    if c == "-":
        return nxt is not None and (nxt in DIGITS or nxt == ".")
    return False


def _read_numeral(src):
    start = src.index
    chars = []
    while src.has_more():
        c = src.current()
        if c.isspace() or c in DELIMITERS:
            break
        chars.append(src.pop())
    text = "".join(chars)
    if not NUMERAL_PATTERN.fullmatch(text):
        raise _lex_error(f"'{text}' is not a numeral", src.source, start)
    if "." in text:
        return float(text)
    return int(text)


def _read_identifier(src):
    chars = []
    while src.has_more() and src.current() in IDENT_CHARS:
        chars.append(src.pop())
    return "".join(chars)


def next_token(src: Buffer):
    """Read the next token from a character buffer.

    Numeral tokens are returned as Python numbers; every other token is
    returned as a str. Returns None when the input is exhausted.
    """
    while src.has_more() and src.current().isspace():
        src.pop()
    if not src.has_more():
        return None

    start = src.index
    c = src.current()

    if c in DELIMITERS:
        src.pop()
        return c
    if _is_numeral_start(src):
        return _read_numeral(src)
    if c in IDENT_START:
        return _read_identifier(src)
    raise _lex_error(f"'{c}' is not a token", src.source, start)


def tokenize(s: str) -> list:
    """Convert a source string into a list of tokens."""
    src = Buffer(s, source=s)
    tokens = []
    while True:
        tok = next_token(src)
        if tok is None:
            return tokens
        tokens.append(tok)


# ---------------------------------------------------------------------------
# Parser
# ---------------------------------------------------------------------------

def _is(tok, text):
    return isinstance(tok, str) and tok == text


def _is_name(tok):
    return isinstance(tok, str) and tok not in DELIMITERS and tok not in KEYWORDS


def _unexpected(tok):
    return SyntaxError(f"Unexpected token '{tok}'")


def _expect(src, text):
    tok = src.current()
    if tok is None:
        raise SyntaxError("Incomplete expression")
    if not _is(tok, text):
        raise _unexpected(tok)
    src.pop()


def _expect_name(src):
    tok = src.current()
    if tok is None:
        raise SyntaxError("Incomplete expression")
    if not _is_name(tok):
        raise _unexpected(tok)
    src.pop()
    return tok


def _parse_operands(src):
    """Parse call arguments; the opening '(' has already been consumed."""
    if _is(src.current(), ")"):
        src.pop()
        return []
    operands = [_parse_expr(src)]
    while _is(src.current(), ","):
        src.pop()
        operands.append(_parse_expr(src))
    _expect(src, ")")
    return operands


def _parse_lambda(src):
    """Parse 'lambda [params]: body'; the 'lambda' keyword has been consumed."""
    params = []
    if not _is(src.current(), ":"):
        params.append(_expect_name(src))
        while _is(src.current(), ","):
            src.pop()
            params.append(_expect_name(src))
    for i, p in enumerate(params):
        if p in params[:i]:
            raise SyntaxError(f"Duplicate parameter '{p}'")
    _expect(src, ":")
    body = _parse_expr(src)
    return LambdaExpr(params, body)


def _parse_primary(src):
    tok = src.current()
    if tok is None:
        raise SyntaxError("Incomplete expression")
    if isinstance(tok, (int, float)):
        src.pop()
        return Literal(tok)
    if _is(tok, "("):
        src.pop()
        expr = _parse_expr(src)
        _expect(src, ")")
        return expr
    if _is(tok, "lambda"):
        src.pop()
        return _parse_lambda(src)
    if _is_name(tok):
        src.pop()
        return Name(tok)
    raise _unexpected(tok)


def _parse_expr(src):
    expr = _parse_primary(src)
    while _is(src.current(), "("):
        src.pop()
        expr = CallExpr(expr, _parse_operands(src))
    return expr


def read(s: str):
    """Tokenize the string and parse exactly one expression from it."""
    tokens = tokenize(s)
    src = Buffer(tokens)
    expr = _parse_expr(src)
    if src.has_more():
        raise _unexpected(src.current())
    return expr
