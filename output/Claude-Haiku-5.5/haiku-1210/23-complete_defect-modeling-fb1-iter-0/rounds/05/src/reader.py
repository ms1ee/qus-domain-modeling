"""Lexical and syntactic analysis for PyCombinator."""

from src.buffer import Buffer
from src.expr import Literal, Name, CallExpr, LambdaExpr

DIGITS = "0123456789"
PUNCTUATION = ("(", ")", ",", ":")
KEYWORD_LAMBDA = "lambda"
NUMERAL_CHARS = frozenset("0123456789.eE+-")
# Tokens after which a leading '-' may begin a negative numeral.
NEGATIVE_PREFIX_CONTEXT = (None, "(", ",", ":", KEYWORD_LAMBDA)


def _is_name_start(c):
    return c.isascii() and (c.isalpha() or c == "_")


def _is_name_char(c):
    return c.isascii() and (c.isalnum() or c == "_")


def _parse_numeral(text):
    if not text or any(c not in NUMERAL_CHARS for c in text):
        raise SyntaxError(f"'{text}' is not a numeral")
    try:
        return int(text)
    except ValueError:
        pass
    try:
        return float(text)
    except ValueError:
        raise SyntaxError(f"'{text}' is not a numeral")


def _starts_numeral(s, i, prev):
    n = len(s)
    c = s[i]
    if c in DIGITS:
        return True
    if c == "." and i + 1 < n and s[i + 1] in DIGITS:
        return True
    if c == "-" and prev in NEGATIVE_PREFIX_CONTEXT:
        if i + 1 < n and s[i + 1] in DIGITS:
            return True
        if i + 2 < n and s[i + 1] == "." and s[i + 2] in DIGITS:
            return True
    return False


def tokenize(s):
    """Split source text into tokens.

    Numeral tokens are returned as Python numbers; every other token is a str.
    """
    tokens = []
    i = 0
    n = len(s)
    prev = None
    while i < n:
        c = s[i]
        if c.isspace():
            i += 1
            continue
        if c in PUNCTUATION:
            tokens.append(c)
            prev = c
            i += 1
            continue
        if _starts_numeral(s, i, prev):
            j = i + 1
            while j < n:
                ch = s[j]
                if ch.isascii() and (ch.isalnum() or ch in "._"):
                    j += 1
                elif ch in "+-" and s[j - 1] in "eE":
                    j += 1
                else:
                    break
            value = _parse_numeral(s[i:j])
            tokens.append(value)
            prev = value
            i = j
            continue
        if _is_name_start(c):
            j = i + 1
            while j < n and _is_name_char(s[j]):
                j += 1
            name = s[i:j]
            tokens.append(name)
            prev = name
            i = j
            continue
        raise SyntaxError(f"'{c}' is not a token")
    return tokens


def next_token(src):
    """Consume and return the next token of the buffer."""
    if not src.has_more():
        raise SyntaxError("Incomplete expression")
    return src.remove_front()


def _is_number(tok):
    return isinstance(tok, (int, float)) and not isinstance(tok, bool)


def _is_name(tok):
    return isinstance(tok, str) and tok not in PUNCTUATION and tok != KEYWORD_LAMBDA


def _expect(src, delim):
    if not src.has_more():
        raise SyntaxError("Incomplete expression")
    tok = src.current()
    if tok != delim:
        raise SyntaxError(f"Expected '{delim}' but found '{tok}'")
    next_token(src)


def _parse_operands(src):
    """Parse call operands; the opening '(' has already been consumed."""
    operands = []
    if src.has_more() and src.current() == ")":
        next_token(src)
        return operands
    while True:
        operands.append(parse_expr(src))
        if not src.has_more():
            raise SyntaxError("Incomplete expression")
        tok = src.current()
        if tok == ",":
            next_token(src)
            continue
        if tok == ")":
            next_token(src)
            return operands
        raise SyntaxError(f"Expected ',' or ')' but found '{tok}'")


def _parse_primary(src):
    if not src.has_more():
        raise SyntaxError("Incomplete expression")
    tok = src.current()
    if _is_number(tok):
        next_token(src)
        return Literal(tok)
    if _is_name(tok):
        next_token(src)
        return Name(tok)
    if tok == "(":
        next_token(src)
        expr = parse_expr(src)
        _expect(src, ")")
        return expr
    raise SyntaxError(f"Unexpected token '{tok}'")


def _parse_lambda(src):
    next_token(src)  # consume 'lambda'
    params = []
    if src.has_more() and src.current() != ":":
        while True:
            if not src.has_more():
                raise SyntaxError("Incomplete expression")
            tok = src.current()
            if not _is_name(tok):
                raise SyntaxError(f"'{tok}' is not a valid parameter name")
            if tok in params:
                raise SyntaxError(f"Duplicate parameter '{tok}'")
            next_token(src)
            params.append(tok)
            if src.has_more() and src.current() == ",":
                next_token(src)
                continue
            break
    _expect(src, ":")
    body = parse_expr(src)
    return LambdaExpr(params, body)


def parse_expr(src):
    """Parse one expression from the buffer."""
    if not src.has_more():
        raise SyntaxError("Incomplete expression")
    if src.current() == KEYWORD_LAMBDA:
        return _parse_lambda(src)
    expr = _parse_primary(src)
    while src.has_more() and src.current() == "(":
        next_token(src)
        operands = _parse_operands(src)
        expr = CallExpr(expr, operands)
    return expr


def read(s):
    """Tokenize the string and parse one expression from it."""
    src = Buffer(tokenize(s))
    return parse_expr(src)


def read_complete(s):
    """Like read, but also reject any tokens left after the expression."""
    src = Buffer(tokenize(s))
    expr = parse_expr(src)
    if src.has_more():
        raise SyntaxError(f"Unexpected token '{src.current()}' after expression")
    return expr
