"""Lexical analysis (tokenize) and syntax analysis (parse) of PyCombinator code."""

from .buffer import Buffer
from .expr import CallExpr, Literal, Name, LambdaExpr

PUNCTUATION = ("(", ")", ",", ":")
KEYWORDS = ("lambda",)
DIGITS = "0123456789"


def _starts_numeral(s, i):
    """Return True if a numeral begins at position i of s."""
    n = len(s)
    c = s[i]
    if c == "-":
        i += 1
        if i >= n:
            return False
        c = s[i]
    if c in DIGITS:
        return True
    return c == "." and i + 1 < n and s[i + 1] in DIGITS


def _parse_numeral(text):
    """Convert numeral text to a Python int or float; raise SyntaxError if malformed."""
    if text.isascii():
        try:
            return int(text)
        except ValueError:
            pass
        try:
            return float(text)
        except ValueError:
            pass
    raise SyntaxError(f"'{text}' is not a numeral")


def tokenize(s):
    """Split s into tokens.

    Numeral tokens are returned as Python numbers; every other token is a str.
    """
    tokens = []
    i = 0
    n = len(s)
    while i < n:
        c = s[i]
        if c.isspace():
            i += 1
            continue
        if c in "(),:":
            tokens.append(c)
            i += 1
            continue
        if _starts_numeral(s, i):
            j = i + 1
            while j < n:
                d = s[j]
                if d.isascii() and (d.isalnum() or d == "."):
                    j += 1
                elif d in "+-" and s[j - 1] in "eE":
                    j += 1
                else:
                    break
            text = s[i:j]
            tokens.append(_parse_numeral(text))
            i = j
            continue
        if c.isascii() and (c.isalpha() or c == "_"):
            j = i + 1
            while j < n and s[j].isascii() and (s[j].isalnum() or s[j] == "_"):
                j += 1
            tokens.append(s[i:j])
            i = j
            continue
        raise SyntaxError(f"'{c}' is not a token")
    return tokens


def next_token(src: Buffer):
    """Consume and return the next token of src, or None at the end."""
    return src.pop()


def _is_numeral(tok):
    return isinstance(tok, (int, float)) and not isinstance(tok, bool)


def _is_identifier(tok):
    return isinstance(tok, str) and tok not in PUNCTUATION and tok not in KEYWORDS


def _unexpected(tok):
    return SyntaxError(f"Unexpected token '{tok}'")


def _read_required(src):
    tok = next_token(src)
    if tok is None:
        raise SyntaxError("Incomplete expression")
    return tok


def _read_expr(src):
    expr = _read_primary(src)
    while src.current() == "(":
        next_token(src)
        operands = []
        if src.current() == ")":
            next_token(src)
        else:
            while True:
                operands.append(_read_expr(src))
                sep = _read_required(src)
                if sep == ",":
                    continue
                if sep == ")":
                    break
                raise _unexpected(sep)
        expr = CallExpr(expr, operands)
    return expr


def _read_primary(src):
    tok = _read_required(src)
    if _is_numeral(tok):
        return Literal(tok)
    if tok == "(":
        expr = _read_expr(src)
        closing = _read_required(src)
        if closing != ")":
            raise _unexpected(closing)
        return expr
    if tok == "lambda":
        parameters = []
        if src.current() == ":":
            next_token(src)
        else:
            while True:
                name = _read_required(src)
                if not _is_identifier(name):
                    raise _unexpected(name)
                if name in parameters:
                    raise SyntaxError(f"Duplicate parameter '{name}'")
                parameters.append(name)
                sep = _read_required(src)
                if sep == ",":
                    continue
                if sep == ":":
                    break
                raise _unexpected(sep)
        body = _read_expr(src)
        return LambdaExpr(parameters, body)
    if _is_identifier(tok):
        return Name(tok)
    raise _unexpected(tok)


def read(s: str):
    """Tokenize s and parse exactly one expression from it."""
    src = Buffer(tokenize(s))
    if not src.has_more():
        raise SyntaxError("Incomplete expression")
    expr = _read_expr(src)
    if src.has_more():
        raise SyntaxError(f"Unexpected token '{src.current()}'")
    return expr
