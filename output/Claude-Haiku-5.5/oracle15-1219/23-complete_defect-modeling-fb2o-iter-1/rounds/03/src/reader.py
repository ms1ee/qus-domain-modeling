"""Lexical analysis (tokenize) and syntax analysis (parse) for PyCombinator."""

from src.buffer import Buffer
from src.expr import Literal, Name, CallExpr, LambdaExpr

PUNCTUATION = ("(", ")", ",", ":")
KEYWORDS = ("lambda",)


def _parse_numeral(text):
    """Convert numeral text to an int or float, or raise SyntaxError."""
    try:
        return int(text)
    except ValueError:
        pass
    try:
        return float(text)
    except ValueError:
        raise SyntaxError(f"'{text}' is not a numeral")


def _is_numeral_start(s, i):
    """Return True if a numeral (possibly signed) starts at position i."""
    n = len(s)
    c = s[i]
    if c.isdigit():
        return True
    if c == "." and i + 1 < n and s[i + 1].isdigit():
        return True
    if c in "+-" and i + 1 < n:
        nxt = s[i + 1]
        if nxt.isdigit():
            return True
        if nxt == "." and i + 2 < n and s[i + 2].isdigit():
            return True
    return False


def tokenize(s):
    """Split source text into tokens.

    Numeral tokens (including signed numerals such as -3 or +2.5) are returned
    as Python numbers; every other token is a str.
    """
    tokens = []
    i = 0
    n = len(s)
    while i < n:
        c = s[i]
        if c.isspace():
            i += 1
            continue
        if c in PUNCTUATION:
            tokens.append(c)
            i += 1
            continue
        if _is_numeral_start(s, i):
            j = i + 1 if c in "+-" else i
            while j < n:
                ch = s[j]
                if ch.isalnum() or ch == ".":
                    j += 1
                elif ch in "+-" and j > i and s[j - 1] in "eE":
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


def next_token(src: Buffer):
    """Consume and return the next token of the buffer.

    Raises SyntaxError if the input ends before the expression is complete.
    """
    if not src.has_more():
        raise SyntaxError("Incomplete expression")
    return src.pop()


def _is_identifier(token):
    return (
        isinstance(token, str)
        and token != ""
        and (token[0].isalpha() or token[0] == "_")
        and token not in KEYWORDS
    )


def _parse_lambda(buf):
    """Parse the remainder of a lambda expression after the 'lambda' keyword."""
    parameters = []
    token = next_token(buf)
    if token == ":":
        pass
    else:
        while True:
            if not _is_identifier(token):
                raise SyntaxError(f"'{token}' is not a parameter name")
            parameters.append(token)
            token = next_token(buf)
            if token == ":":
                break
            if token == ",":
                token = next_token(buf)
                continue
            raise SyntaxError(f"'{token}' is not ',' or ':'")
    body = _parse_expr(buf)
    return LambdaExpr(parameters, body)


def _parse_primary(buf):
    token = next_token(buf)
    if isinstance(token, (int, float)):
        return Literal(token)
    if token == "(":
        expr = _parse_expr(buf)
        closing = next_token(buf)
        if closing != ")":
            raise SyntaxError(f"'{closing}' is not ')'")
        return expr
    if token == "lambda":
        return _parse_lambda(buf)
    if _is_identifier(token):
        return Name(token)
    raise SyntaxError(f"'{token}' cannot start an expression")


def _parse_expr(buf):
    expr = _parse_primary(buf)
    while buf.has_more() and buf.peek() == "(":
        buf.pop()
        operands = []
        if buf.has_more() and buf.peek() == ")":
            buf.pop()
        else:
            while True:
                operands.append(_parse_expr(buf))
                token = next_token(buf)
                if token == ")":
                    break
                if token == ",":
                    continue
                raise SyntaxError(f"'{token}' is not ',' or ')'")
        expr = CallExpr(expr, operands)
    return expr


def read(s: str):
    """Tokenize the string and parse exactly one expression from it."""
    buf = Buffer(tokenize(s))
    expr = _parse_expr(buf)
    if buf.has_more():
        raise SyntaxError(f"'{buf.peek()}' is not expected here")
    return expr
