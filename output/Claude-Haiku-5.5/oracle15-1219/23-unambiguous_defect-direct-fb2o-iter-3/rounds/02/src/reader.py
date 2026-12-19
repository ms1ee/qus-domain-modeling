"""Lexical analysis (tokenize) and syntactic analysis (parsing) for PyCombinator."""

import string

from src.buffer import Buffer
from src.expr import Literal, Name, CallExpr, LambdaExpr

WHITESPACE = frozenset(" \t\r\n\f\v")
DELIMITERS = frozenset("(),:")
OPERATOR_CHARS = frozenset("+-*/%<>=")

_DIGITS = frozenset(string.digits)
_IDENT_START = frozenset(string.ascii_letters + "_")
_IDENT_CHARS = _IDENT_START | _DIGITS


def _scan_numeral(s, i):
    """Return the end index of a numeral starting at i (may begin with a sign)."""
    n = len(s)
    j = i
    if j < n and s[j] in "+-":
        j += 1
    while j < n:
        ch = s[j]
        if ch in _IDENT_CHARS or ch == ".":
            j += 1
        elif ch in "+-" and j > i and s[j - 1] in "eE" and not s[i:j].lower().startswith(("0x")):
            j += 1
        else:
            break
    return j


def _parse_numeral(text):
    """Convert numeral text to int or float; raise SyntaxError if malformed."""
    # Hexadecimal, octal and binary prefixes, and plain decimal integers
    # (including leading zeros and digit separators).
    for base in (0, 10):
        try:
            return int(text, base)
        except ValueError:
            pass
    try:
        return float(text)
    except ValueError:
        raise SyntaxError(f"'{text}' is not a numeral") from None


def _sign_numeral_allowed(s, i, tokens):
    """A leading sign starts a negative numeral only in prefix/argument position."""
    n = len(s)
    if i + 1 >= n:
        return False
    nxt = s[i + 1]
    digit_follows = nxt in _DIGITS or (
        nxt == "." and i + 2 < n and s[i + 2] in _DIGITS
    )
    if not digit_follows:
        return False
    return not tokens or (isinstance(tokens[-1], str) and tokens[-1] in ("(", ","))


def tokenize(s):
    """Convert a string into a list of tokens.

    Numerals become Python int/float objects; every other token is a str.
    """
    tokens = []
    i = 0
    n = len(s)
    while i < n:
        c = s[i]
        if c in WHITESPACE:
            i += 1
        elif c in DELIMITERS:
            tokens.append(c)
            i += 1
        elif (c in _DIGITS or (c == "." and i + 1 < n and s[i + 1] in _DIGITS)
              or (c in "+-" and _sign_numeral_allowed(s, i, tokens))):
            j = _scan_numeral(s, i)
            text = s[i:j]
            tokens.append(_parse_numeral(text))
            i = j
        elif c in OPERATOR_CHARS:
            j = i
            while j < n and s[j] in OPERATOR_CHARS:
                j += 1
            tokens.append(s[i:j])
            i = j
        elif c in _IDENT_START:
            j = i
            while j < n and s[j] in _IDENT_CHARS:
                j += 1
            tokens.append(s[i:j])
            i = j
        else:
            raise SyntaxError(f"'{c}' is not a token")
    return tokens


def next_token(src):
    """Consume and return the next token from the Buffer.

    Raises SyntaxError("Incomplete expression") if no tokens remain.
    """
    if not src.has_more():
        raise SyntaxError("Incomplete expression")
    return src.pop()


def _is_identifier(token):
    return isinstance(token, str) and token != "" and token[0] in _IDENT_START \
        and all(ch in _IDENT_CHARS for ch in token)


def _expect(src, expected):
    token = next_token(src)
    if token != expected:
        raise SyntaxError(f"Unexpected token '{token}'")


def _read_args(src):
    """Read call arguments after '(' has been consumed, including the ')'."""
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
            raise SyntaxError(f"Unexpected token '{token}'")


def _read_lambda(src):
    """Read a lambda expression after the 'lambda' keyword has been consumed."""
    parameters = []
    if src.has_more() and src.current() == ":":
        src.pop()
    else:
        while True:
            token = next_token(src)
            if not _is_identifier(token):
                raise SyntaxError(f"Unexpected token '{token}'")
            parameters.append(token)
            token = next_token(src)
            if token == ":":
                break
            if token != ",":
                raise SyntaxError(f"Unexpected token '{token}'")
    body = read_expr(src)
    return LambdaExpr(parameters, body)


def _read_atom(src):
    """Read an atomic expression: literal, name, parenthesized expr, or lambda."""
    token = next_token(src)
    if isinstance(token, (int, float)):
        return Literal(token)
    if token == "(":
        expr = read_expr(src)
        _expect(src, ")")
        return expr
    if token == "lambda":
        return _read_lambda(src)
    if token in DELIMITERS:
        raise SyntaxError(f"Unexpected token '{token}'")
    return Name(token)


def read_expr(src):
    """Parse one expression (with optional call suffixes) from the Buffer."""
    expr = _read_atom(src)
    while src.has_more() and src.current() == "(":
        src.pop()
        operands = _read_args(src)
        expr = CallExpr(expr, operands)
    return expr


def read(s):
    """Tokenize the string and parse exactly one expression from it."""
    src = Buffer(tokenize(s))
    expr = read_expr(src)
    if src.has_more():
        raise SyntaxError(f"Unexpected token '{src.current()}'")
    return expr
