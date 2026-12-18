"""Lexical analysis and syntax analysis for PyCombinator."""

import string

from src.buffer import Buffer
from src.expr import CallExpr, LambdaExpr, Literal, Name

_PUNCTUATION = {"(", ")", ",", ":"}
_KEYWORDS = {"lambda"}
_WHITESPACE = " \t\r\n\f\v"
_IDENT_START = set(string.ascii_letters + "_")
_IDENT_BODY = _IDENT_START | set(string.digits)
_NUMERAL_BODY = set(string.ascii_letters + string.digits + ".")
_SIGNS = "+-"


def _error(message, position):
    """Create a SyntaxError that records a 1-based column in its offset."""
    err = SyntaxError(message)
    err.offset = position + 1
    return err


def _to_numeral(text, start):
    """Convert numeral text into an int or float, or raise SyntaxError."""
    try:
        return int(text)
    except ValueError:
        pass
    try:
        return float(text)
    except ValueError:
        raise _error(f"'{text}' is not a numeral", start)


def _starts_numeral(src: Buffer):
    """Return True if the buffer's current position begins a numeral."""
    ch = src.current()
    if ch is None:
        return False
    if ch in string.digits or ch == ".":
        return True
    if ch in _SIGNS:
        pos = src.position + 1
        nxt = src.source[pos] if pos < len(src.source) else None
        return nxt is not None and (nxt in string.digits or nxt == ".")
    return False


def next_token(src: Buffer):
    """Scan and return the next token from the buffer.

    Numerals are returned as Python numbers, every other token as str.
    Returns None when the buffer is exhausted.
    """
    while src.has_more() and src.current() in _WHITESPACE:
        src.pop()
    ch = src.current()
    if ch is None:
        return None
    start = src.position

    if ch in "(),:":
        src.pop()
        return ch

    if ch in _IDENT_START:
        chars = []
        while src.has_more() and src.current() in _IDENT_BODY:
            chars.append(src.pop())
        return "".join(chars)

    if _starts_numeral(src):
        chars = [src.pop()]
        while src.has_more():
            c = src.current()
            if c in _NUMERAL_BODY:
                chars.append(src.pop())
            elif c in _SIGNS and chars[-1] in "eE":
                chars.append(src.pop())
            else:
                break
        return _to_numeral("".join(chars), start)

    src.pop()
    raise _error(f"'{ch}' is not a token", start)


def tokenize(s: str) -> list:
    """Convert a source string into a list of tokens."""
    src = Buffer(s)
    tokens = []
    while True:
        token = next_token(src)
        if token is None:
            break
        tokens.append(token)
    return tokens


def _is_number(tok):
    return not isinstance(tok, str)


def _is_name(tok):
    return isinstance(tok, str) and tok not in _PUNCTUATION and tok not in _KEYWORDS


def _unexpected(tok):
    return SyntaxError(f"Unexpected token '{tok}'")


def _expect(tokens, i, want):
    if i >= len(tokens):
        raise SyntaxError("Incomplete expression")
    if tokens[i] != want:
        raise _unexpected(tokens[i])
    return i + 1


def _parse_primary(tokens, i):
    if i >= len(tokens):
        raise SyntaxError("Incomplete expression")
    tok = tokens[i]
    if _is_number(tok):
        return Literal(tok), i + 1
    if tok == "(":
        expr, i = _parse(tokens, i + 1)
        i = _expect(tokens, i, ")")
        return expr, i
    if _is_name(tok):
        return Name(tok), i + 1
    raise _unexpected(tok)


def _parse_operands(tokens, i):
    """Parse call arguments; i points just after the opening parenthesis."""
    operands = []
    if i < len(tokens) and tokens[i] == ")":
        return operands, i + 1
    while True:
        expr, i = _parse(tokens, i)
        operands.append(expr)
        if i >= len(tokens):
            raise SyntaxError("Incomplete expression")
        if tokens[i] == ",":
            i += 1
            continue
        if tokens[i] == ")":
            return operands, i + 1
        raise _unexpected(tokens[i])


def _parse_lambda(tokens, i):
    """Parse a lambda expression; i points at the 'lambda' keyword."""
    i += 1
    params = []
    if i < len(tokens) and tokens[i] != ":":
        while True:
            if i >= len(tokens):
                raise SyntaxError("Incomplete expression")
            if not _is_name(tokens[i]):
                raise _unexpected(tokens[i])
            params.append(tokens[i])
            i += 1
            if i < len(tokens) and tokens[i] == ",":
                i += 1
                continue
            break
    i = _expect(tokens, i, ":")
    body, i = _parse(tokens, i)
    return LambdaExpr(params, body), i


def _parse(tokens, i):
    """Parse one expression starting at index i; return (expr, next_index)."""
    if i < len(tokens) and tokens[i] == "lambda":
        return _parse_lambda(tokens, i)
    expr, i = _parse_primary(tokens, i)
    while i < len(tokens) and tokens[i] == "(":
        operands, i = _parse_operands(tokens, i + 1)
        expr = CallExpr(expr, operands)
    return expr, i


def read(s: str):
    """Tokenize the string and parse one expression from its beginning.

    Tokens following the first complete expression are ignored.
    """
    tokens = tokenize(s)
    if not tokens:
        raise SyntaxError("Incomplete expression")
    expr, _ = _parse(tokens, 0)
    return expr
