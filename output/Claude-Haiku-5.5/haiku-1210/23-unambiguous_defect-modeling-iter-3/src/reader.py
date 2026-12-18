"""Lexical and syntax analysis for PyCombinator."""

from src.buffer import Buffer
from src.expr import Literal, Name, CallExpr, LambdaExpr

DELIMITERS = ("(", ")", ",", ":")
KEYWORD_LAMBDA = "lambda"


def _is_ascii_letter(c):
    return ("a" <= c <= "z") or ("A" <= c <= "Z")


def _is_ascii_digit(c):
    return "0" <= c <= "9"


def _is_name_start(c):
    return _is_ascii_letter(c) or c == "_"


def _is_name_char(c):
    return _is_name_start(c) or _is_ascii_digit(c)


def _scan_numeral(s, start):
    """Return the end index of a numeral-like run starting at `start`."""
    end = start
    n = len(s)
    while end < n:
        c = s[end]
        if _is_name_char(c) or c == ".":
            end += 1
        elif c in "+-" and end > start and s[end - 1] in "eE":
            end += 1
        else:
            break
    return end


def _to_numeral(text):
    """Convert numeral text into an int or float, or raise SyntaxError."""
    if "_" not in text:
        if text.isdigit() and text.isascii():
            return int(text)
        try:
            return float(text)
        except ValueError:
            pass
    raise SyntaxError(f"'{text}' is not a numeral")


def tokenize(s):
    """Split source text into tokens.

    Numerals become Python numbers; every other token becomes a str.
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
        elif _is_name_start(c):
            end = i + 1
            while end < n and _is_name_char(s[end]):
                end += 1
            tokens.append(s[i:end])
            i = end
        elif _is_ascii_digit(c) or (c == "." and i + 1 < n and _is_ascii_digit(s[i + 1])):
            end = _scan_numeral(s, i)
            tokens.append(_to_numeral(s[i:end]))
            i = end
        else:
            raise SyntaxError(f"'{c}' is not a token")
    return tokens


def next_token(src: Buffer):
    """Consume and return the next token of the buffer."""
    if not src.has_more():
        raise SyntaxError("Incomplete expression")
    return src.pop()


def _peek(src):
    if not src.has_more():
        raise SyntaxError("Incomplete expression")
    return src.current()


def _is_numeral(tok):
    return isinstance(tok, (int, float))


def _is_name(tok):
    return isinstance(tok, str) and tok not in DELIMITERS and tok != KEYWORD_LAMBDA


def _expect(src, expected):
    tok = next_token(src)
    if tok != expected:
        raise SyntaxError(f"Unexpected token '{tok}'")


def _parse_expression(src):
    if _peek(src) == KEYWORD_LAMBDA:
        return _parse_lambda(src)
    expr = _parse_primary(src)
    while src.has_more() and src.current() == "(":
        next_token(src)
        expr = CallExpr(expr, _parse_operands(src))
    return expr


def _parse_primary(src):
    tok = next_token(src)
    if _is_numeral(tok):
        return Literal(tok)
    if tok == "(":
        expr = _parse_expression(src)
        _expect(src, ")")
        return expr
    if _is_name(tok):
        return Name(tok)
    raise SyntaxError(f"Unexpected token '{tok}'")


def _parse_operands(src):
    """Parse call operands after the opening parenthesis has been consumed."""
    operands = []
    if src.has_more() and src.current() == ")":
        next_token(src)
        return operands
    while True:
        operands.append(_parse_expression(src))
        tok = next_token(src)
        if tok == ")":
            return operands
        if tok != ",":
            raise SyntaxError(f"Unexpected token '{tok}'")


def _parse_lambda(src):
    next_token(src)  # consume 'lambda'
    params = []
    if _peek(src) == ":":
        next_token(src)
    else:
        while True:
            tok = next_token(src)
            if not _is_name(tok):
                raise SyntaxError(f"Unexpected token '{tok}'")
            if tok in params:
                raise SyntaxError(f"Duplicate parameter '{tok}'")
            params.append(tok)
            tok = next_token(src)
            if tok == ":":
                break
            if tok != ",":
                raise SyntaxError(f"Unexpected token '{tok}'")
    body = _parse_expression(src)
    return LambdaExpr(params, body)


def read(s: str):
    """Tokenize the string and parse exactly one expression from it."""
    buf = Buffer(tokenize(s))
    if not buf.has_more():
        raise SyntaxError("Incomplete expression")
    expr = _parse_expression(buf)
    if buf.has_more():
        raise SyntaxError(f"Unexpected token '{buf.current()}'")
    return expr
