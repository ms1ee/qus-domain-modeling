"""Lexical analysis and syntax analysis for PyCombinator.

Grammar (informal):
    expr      := primary ( '(' arguments ')' )*
    primary   := NUMBER | NAME | '(' expr ')' | lambda_expr
    lambda_expr := 'lambda' [ NAME (',' NAME)* ] ':' expr
    arguments := [ expr (',' expr)* ]
"""

from src.buffer import Buffer
from src.expr import Literal, Name, CallExpr, LambdaExpr

DELIMITERS = ("(", ")", ",", ":")
KEYWORDS = ("lambda",)

_DIGITS = "0123456789"
_LETTERS = "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ"
_NUMERAL_CHARS = _DIGITS + _LETTERS + "._"
_IDENT_START = _LETTERS + "_"
_IDENT_CHARS = _IDENT_START + _DIGITS
_RADIX_PREFIXES = ("0x", "0o", "0b")


def _parse_numeral(text):
    """Convert numeral text into an int or float, or raise SyntaxError."""
    if text[:2].lower() in _RADIX_PREFIXES:
        try:
            return int(text, 0)
        except ValueError:
            raise SyntaxError(f"'{text}' is not a numeral") from None
    try:
        return int(text)
    except ValueError:
        pass
    try:
        return float(text)
    except ValueError:
        raise SyntaxError(f"'{text}' is not a numeral") from None


def _scan_numeral(s, start):
    """Return the end index of a numeral body beginning at ``start``.

    A numeral body is a maximal run of numeral characters. An exponent sign
    directly after 'e'/'E' is included when followed by a digit
    (e.g. ``1e-3``, ``2.5E+10``).
    """
    n = len(s)
    j = start
    while j < n:
        ch = s[j]
        if ch in _NUMERAL_CHARS:
            if (
                ch in "eE"
                and j + 2 < n
                and s[j + 1] in "+-"
                and s[j + 2] in _DIGITS
            ):
                j += 2
                continue
            j += 1
            continue
        break
    return j


def _operand_expected(tokens):
    """Return True if the next token must start an operand."""
    if not tokens:
        return True
    last = tokens[-1]
    return isinstance(last, str) and last in ("(", ",", ":")


def _signed_numeral_start(s, i, tokens):
    """Return True if a '+' or '-' at index i starts a signed numeral."""
    n = len(s)
    if s[i] not in "+-" or not _operand_expected(tokens) or i + 1 >= n:
        return False
    if s[i + 1] in _DIGITS:
        return True
    return s[i + 1] == "." and i + 2 < n and s[i + 2] in _DIGITS


def tokenize(s):
    """Split source text into tokens.

    Numeral tokens are returned as Python numbers; every other token is a str.
    A leading '+' or '-' directly attached to a numeral is part of the numeral
    when an operand is expected (at the start, after '(', ',' or ':').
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
        if _signed_numeral_start(s, i, tokens):
            j = _scan_numeral(s, i + 1)
            text = s[i + 1:j]
            value = _parse_numeral(text)
            tokens.append(-value if c == "-" else value)
            i = j
            continue
        if c in _DIGITS or c == ".":
            j = _scan_numeral(s, i + 1)
            tokens.append(_parse_numeral(s[i:j]))
            i = j
            continue
        if c in _IDENT_START:
            j = i + 1
            while j < n and s[j] in _IDENT_CHARS:
                j += 1
            tokens.append(s[i:j])
            i = j
            continue
        raise SyntaxError(f"'{c}' is not a token")
    return tokens


def next_token(src):
    """Consume and return the next token of the buffer ``src``."""
    return src.pop()


def _is_numeral(tok):
    return isinstance(tok, (int, float)) and not isinstance(tok, bool)


def _is_name(tok):
    return isinstance(tok, str) and tok not in DELIMITERS and tok not in KEYWORDS


def _expect(src, expected):
    tok = src.current()
    if tok is None:
        raise SyntaxError("Incomplete expression")
    if tok != expected:
        raise SyntaxError(f"Expected '{expected}' but found '{tok}'")
    src.pop()


def _read_lambda(src):
    """Parse the remainder of a lambda expression after the 'lambda' keyword."""
    params = []
    if src.current() != ":":
        while True:
            tok = next_token(src)
            if not _is_name(tok):
                raise SyntaxError(f"Unexpected token '{tok}'")
            if tok in params:
                raise SyntaxError(f"Duplicate parameter '{tok}'")
            params.append(tok)
            if src.current() == ",":
                src.pop()
                continue
            break
    _expect(src, ":")
    body = read_expr(src)
    return LambdaExpr(params, body)


def _read_arguments(src):
    """Parse call arguments after the opening parenthesis has been consumed."""
    operands = []
    if src.current() == ")":
        src.pop()
        return operands
    while True:
        operands.append(read_expr(src))
        if src.current() == ",":
            src.pop()
            continue
        _expect(src, ")")
        return operands


def read_expr(src):
    """Parse one expression from the buffer ``src``."""
    tok = next_token(src)
    if _is_numeral(tok):
        expr = Literal(tok)
    elif tok == "lambda":
        return _read_lambda(src)
    elif tok == "(":
        expr = read_expr(src)
        _expect(src, ")")
    elif _is_name(tok):
        expr = Name(tok)
    else:
        raise SyntaxError(f"Unexpected token '{tok}'")

    while src.current() == "(":
        src.pop()
        operands = _read_arguments(src)
        expr = CallExpr(expr, operands)
    return expr


def read(s):
    """Tokenize the string ``s`` and parse exactly one expression from it."""
    src = Buffer(tokenize(s))
    if not src.has_more():
        raise SyntaxError("Incomplete expression")
    expr = read_expr(src)
    if src.has_more():
        raise SyntaxError(f"Unexpected token '{src.current()}'")
    return expr
