"""Lexical analysis and syntax analysis for PyCombinator."""

from src.buffer import Buffer
from src.expr import Literal, Name, CallExpr, LambdaExpr

DELIMITERS = ("(", ")", ",", ":")


def _is_digit(c):
    return "0" <= c <= "9"


def _is_numeral_start(s, i):
    """Return True if a numeral begins at position i of s."""
    n = len(s)
    c = s[i]
    if _is_digit(c):
        return True
    if c == "." and i + 1 < n and _is_digit(s[i + 1]):
        return True
    if c == "-":
        if i + 1 < n and _is_digit(s[i + 1]):
            return True
        if i + 2 < n and s[i + 1] == "." and _is_digit(s[i + 2]):
            return True
    return False


def _parse_numeral(text):
    """Convert numeral text to a Python int or float."""
    try:
        return int(text)
    except ValueError:
        pass
    try:
        return float(text)
    except ValueError:
        raise SyntaxError(f"'{text}' is not a numeral")


def tokenize(s):
    """Split source text into tokens.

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
        if c in DELIMITERS:
            tokens.append(c)
            i += 1
            continue
        if c.isalpha() or c == "_":
            j = i
            while j < n and (s[j].isalnum() or s[j] == "_"):
                j += 1
            tokens.append(s[i:j])
            i = j
            continue
        if _is_numeral_start(s, i):
            j = i
            if s[j] == "-":
                j += 1
            while j < n and (s[j].isalnum() or s[j] in "._"):
                j += 1
            tokens.append(_parse_numeral(s[i:j]))
            i = j
            continue
        raise SyntaxError(f"'{c}' is not a token")
    return tokens


def next_token(src: Buffer):
    """Consume and return the next token of src.

    Raises SyntaxError("Incomplete expression") if no tokens remain.
    """
    if not src.has_more():
        raise SyntaxError("Incomplete expression")
    return src.pop()


def _is_number_token(tok):
    return isinstance(tok, (int, float))


def _is_identifier(tok):
    return isinstance(tok, str) and tok.isidentifier() and tok != "lambda"


def _peek_is(src, token):
    return src.has_more() and src.current() == token


def _parse_expr(src):
    """Parse an expression: a primary followed by zero or more call suffixes."""
    expr = _parse_primary(src)
    while _peek_is(src, "("):
        next_token(src)  # consume '('
        operands = []
        if _peek_is(src, ")"):
            next_token(src)
        else:
            while True:
                operands.append(_parse_expr(src))
                tok = next_token(src)
                if tok == ")":
                    break
                if tok != ",":
                    raise SyntaxError(f"'{tok}' is not expected here")
        expr = CallExpr(expr, operands)
    return expr


def _parse_primary(src):
    """Parse a literal, name, parenthesized expression or lambda expression."""
    tok = next_token(src)
    if _is_number_token(tok):
        return Literal(tok)
    if tok == "(":
        expr = _parse_expr(src)
        close = next_token(src)
        if close != ")":
            raise SyntaxError(f"'{close}' is not expected here, expected ')'")
        return expr
    if tok == "lambda":
        params = []
        if _peek_is(src, ":"):
            next_token(src)
        else:
            while True:
                name = next_token(src)
                if not _is_identifier(name):
                    raise SyntaxError(f"'{name}' is not a parameter name")
                params.append(name)
                sep = next_token(src)
                if sep == ":":
                    break
                if sep != ",":
                    raise SyntaxError(f"'{sep}' is not expected here")
        body = _parse_expr(src)
        return LambdaExpr(params, body)
    if _is_identifier(tok):
        return Name(tok)
    raise SyntaxError(f"'{tok}' is not expected here")


def read(s: str):
    """Tokenize the string and parse exactly one expression from it."""
    tokens = tokenize(s)
    src = Buffer(tokens)
    expr = _parse_expr(src)
    if src.has_more():
        raise SyntaxError(f"'{src.current()}' is not expected here")
    return expr
