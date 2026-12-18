"""Lexical and syntactic analysis of PyCombinator source text."""

from src.buffer import Buffer
from src.expr import Literal, Name, CallExpr, LambdaExpr

_DELIMITERS = ("(", ")", ",", ":")
_KEYWORD = "lambda"


def _is_ascii_letter(c):
    return ("a" <= c <= "z") or ("A" <= c <= "Z")


def _is_digit(c):
    return "0" <= c <= "9"


def _is_name_char(c):
    return _is_ascii_letter(c) or _is_digit(c) or c == "_"


def _syntax_error(message, offset):
    error = SyntaxError(message)
    error.offset = offset
    return error


def _parse_numeral(text, position):
    try:
        return int(text)
    except ValueError:
        pass
    try:
        return float(text)
    except ValueError:
        raise _syntax_error(f"'{text}' is not a numeral", position + 1)


def tokenize(s):
    """Convert source text into a list of tokens.

    Numeral tokens are Python numbers; every other token is a str.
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
        if c in _DELIMITERS:
            tokens.append(c)
            i += 1
            continue
        if _is_digit(c) or (c == "." and i + 1 < n and _is_digit(s[i + 1])):
            j = i
            while j < n and (_is_name_char(s[j]) or s[j] == "."):
                j += 1
            tokens.append(_parse_numeral(s[i:j], i))
            i = j
            continue
        if _is_ascii_letter(c) or c == "_":
            j = i
            while j < n and _is_name_char(s[j]):
                j += 1
            tokens.append(s[i:j])
            i = j
            continue
        raise _syntax_error(f"'{c}' is not a token", i + 1)
    return tokens


def next_token(src: Buffer):
    """Consume and return the next token from the buffer."""
    if not src.has_more():
        raise SyntaxError("Incomplete expression")
    return src.pop()


def _is_identifier(token):
    return isinstance(token, str) and token != _KEYWORD and token.isidentifier()


def _parse_primary(src):
    token = next_token(src)
    if isinstance(token, (int, float)):
        return Literal(token)
    if token == "(":
        expr = _parse_expr(src)
        closing = next_token(src)
        if closing != ")":
            raise SyntaxError(f"Unexpected token '{closing}', expected ')'")
        return expr
    if token == _KEYWORD:
        return _parse_lambda(src)
    if _is_identifier(token):
        return Name(token)
    raise SyntaxError(f"Unexpected token '{token}'")


def _parse_lambda(src):
    params = []
    if src.peek() != ":":
        while True:
            token = next_token(src)
            if not _is_identifier(token):
                raise SyntaxError(f"'{token}' is not a parameter name")
            if token in params:
                raise SyntaxError(f"Duplicate parameter '{token}'")
            params.append(token)
            if src.peek() == ",":
                next_token(src)
                continue
            break
    colon = next_token(src)
    if colon != ":":
        raise SyntaxError(f"Unexpected token '{colon}', expected ':'")
    body = _parse_expr(src)
    return LambdaExpr(params, body)


def _parse_expr(src):
    expr = _parse_primary(src)
    while src.peek() == "(":
        next_token(src)
        operands = []
        if src.peek() == ")":
            next_token(src)
        else:
            while True:
                operands.append(_parse_expr(src))
                token = next_token(src)
                if token == ")":
                    break
                if token != ",":
                    raise SyntaxError(
                        f"Unexpected token '{token}', expected ',' or ')'"
                    )
        expr = CallExpr(expr, operands)
    return expr


def read(s: str):
    """Tokenize the string and parse exactly one expression."""
    src = Buffer(tokenize(s))
    if not src.has_more():
        raise SyntaxError("Incomplete expression")
    expr = _parse_expr(src)
    if src.has_more():
        raise SyntaxError(f"Unexpected token '{src.peek()}'")
    return expr
