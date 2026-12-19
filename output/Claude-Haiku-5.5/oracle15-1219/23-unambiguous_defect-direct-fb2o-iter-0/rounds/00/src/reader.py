"""Lexical analysis and syntax analysis for PyCombinator."""

from src.buffer import Buffer
from src.expr import Literal, Name, CallExpr, LambdaExpr

DELIMITERS = "(),:"
DIGITS = "0123456789"
KEYWORD_LAMBDA = "lambda"


def _parse_numeral(text):
    """Convert numeral text to an int or float, raising SyntaxError if malformed."""
    try:
        if all(ch in DIGITS for ch in text):
            return int(text)
        return float(text)
    except ValueError:
        raise SyntaxError(f"'{text}' is not a numeral") from None


def tokenize(s):
    """Split a string into tokens.

    Numeral tokens are returned as Python numbers; every other token is a str.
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
        if c in DIGITS or (c == "." and i + 1 < n and s[i + 1] in DIGITS):
            j = i
            while j < n:
                ch = s[j]
                if ch.isalnum() and ch.isascii() or ch == ".":
                    j += 1
                elif ch in "+-" and j > i and s[j - 1] in "eE" and s[i:j].replace(".", "").isdigit() is False \
                        and _looks_like_exponent(s[i:j]):
                    j += 1
                else:
                    break
            tokens.append(_parse_numeral(s[i:j]))
            i = j
            continue
        if c.isalpha() or c == "_":
            j = i
            while j < n and (s[j].isalnum() or s[j] == "_"):
                j += 1
            tokens.append(s[i:j])
            i = j
            continue
        raise SyntaxError(f"'{c}' is not a token")
    return tokens


def _looks_like_exponent(text):
    """Return True if text is a numeral prefix ending in an exponent marker (e.g. '1.5e')."""
    if not text or text[0] not in DIGITS + ".":
        return False
    mantissa = text[:-1]
    return bool(mantissa) and all(ch in DIGITS + ".e" for ch in mantissa.lower()) \
        and mantissa.lower().count("e") == 0 and mantissa[-1] in DIGITS + "."


def next_token(src):
    """Consume and return the next token from the buffer.

    Raises SyntaxError("Incomplete expression") if no tokens remain.
    """
    if not src.has_more():
        raise SyntaxError("Incomplete expression")
    return src.pop()


def _is_number(tok):
    return isinstance(tok, (int, float))


def _is_name(tok):
    return isinstance(tok, str) and tok.isidentifier() and tok != KEYWORD_LAMBDA


def _expect(src, expected):
    tok = next_token(src)
    if tok != expected:
        raise SyntaxError(f"Expected '{expected}' but got '{tok}'")


def _read_lambda(src):
    """Read the parameters and body of a lambda expression; 'lambda' is already consumed."""
    parameters = []
    if src.current() == ":":
        src.pop()
    else:
        while True:
            tok = next_token(src)
            if not _is_name(tok):
                raise SyntaxError(f"Invalid parameter '{tok}'")
            if tok in parameters:
                raise SyntaxError(f"Duplicate parameter '{tok}'")
            parameters.append(tok)
            nxt = next_token(src)
            if nxt == ":":
                break
            if nxt != ",":
                raise SyntaxError(f"Expected ',' or ':' but got '{nxt}'")
    body = read_expr(src)
    return LambdaExpr(parameters, body)


def _read_operands(src):
    """Read call operands up to and including the closing parenthesis."""
    operands = []
    if src.current() == ")":
        src.pop()
        return operands
    while True:
        operands.append(read_expr(src))
        tok = next_token(src)
        if tok == ")":
            return operands
        if tok != ",":
            raise SyntaxError(f"Expected ',' or ')' but got '{tok}'")


def read_expr(src):
    """Parse one expression from the buffer."""
    tok = next_token(src)
    if _is_number(tok):
        expr = Literal(tok)
    elif tok == KEYWORD_LAMBDA:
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
        operands = _read_operands(src)
        expr = CallExpr(expr, operands)
    return expr


def read(s):
    """Tokenize the string and parse exactly one expression from it."""
    src = Buffer(tokenize(s))
    if not src.has_more():
        raise SyntaxError("Incomplete expression")
    expr = read_expr(src)
    if src.has_more():
        raise SyntaxError(f"Unexpected token '{src.current()}' after expression")
    return expr
