"""Lexical analysis and syntax analysis for PyCombinator."""

from src.buffer import Buffer
from src.expr import Literal, Name, CallExpr, LambdaExpr

DELIMITERS = ('(', ')', ',', ':')
KEYWORDS = ('lambda',)


def _is_digit(c):
    return '0' <= c <= '9'


def _is_name(token):
    return (isinstance(token, str)
            and token not in DELIMITERS
            and token not in KEYWORDS)


def _starts_numeral(s, i):
    c = s[i]
    nxt = s[i + 1] if i + 1 < len(s) else ''
    if _is_digit(c):
        return True
    if c == '.' and nxt != '' and _is_digit(nxt):
        return True
    if c == '-' and nxt != '' and (_is_digit(nxt) or nxt == '.'):
        return True
    return False


def _to_numeral(text):
    try:
        return int(text)
    except ValueError:
        pass
    try:
        return float(text)
    except ValueError:
        raise SyntaxError(f"'{text}' is not a numeral") from None


def tokenize(s):
    """Split the string into tokens.

    Numeral tokens are returned as Python numbers, every other token as str.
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
        elif _starts_numeral(s, i):
            start = i
            if c == '-':
                i += 1
            while i < n and (s[i].isalnum() or s[i] in '._'):
                i += 1
            tokens.append(_to_numeral(s[start:i]))
        elif c.isalpha() or c == '_':
            start = i
            while i < n and (s[i].isalnum() or s[i] == '_'):
                i += 1
            tokens.append(s[start:i])
        else:
            raise SyntaxError(f"'{c}' is not a token")
    return tokens


def next_token(src: Buffer):
    """Consume and return the next token of the buffer."""
    if not src.has_more():
        raise SyntaxError("Incomplete expression")
    return src.pop()


def _parse_expr(src):
    expr = _parse_primary(src)
    while src.has_more() and src.current() == '(':
        src.pop()
        operands = _parse_operands(src)
        expr = CallExpr(expr, operands)
    return expr


def _parse_operands(src):
    operands = []
    if src.has_more() and src.current() == ')':
        src.pop()
        return operands
    while True:
        operands.append(_parse_expr(src))
        tok = next_token(src)
        if tok == ',':
            continue
        if tok == ')':
            return operands
        raise SyntaxError(f"Unexpected token '{tok}'")


def _parse_primary(src):
    tok = next_token(src)
    if isinstance(tok, (int, float)):
        return Literal(tok)
    if tok == '(':
        expr = _parse_expr(src)
        close = next_token(src)
        if close != ')':
            raise SyntaxError(f"Unexpected token '{close}'")
        return expr
    if tok == 'lambda':
        return _parse_lambda(src)
    if _is_name(tok):
        return Name(tok)
    raise SyntaxError(f"Unexpected token '{tok}'")


def _parse_lambda(src):
    params = []
    if src.has_more() and src.current() == ':':
        src.pop()
    else:
        while True:
            tok = next_token(src)
            if not _is_name(tok):
                raise SyntaxError(f"Invalid parameter '{tok}'")
            if tok in params:
                raise SyntaxError(f"Duplicate parameter '{tok}'")
            params.append(tok)
            sep = next_token(src)
            if sep == ':':
                break
            if sep != ',':
                raise SyntaxError(f"Unexpected token '{sep}'")
    body = _parse_expr(src)
    return LambdaExpr(params, body)


def read(s: str):
    """Tokenize the string and parse exactly one expression from it."""
    src = Buffer(tokenize(s))
    expr = _parse_expr(src)
    if src.has_more():
        raise SyntaxError(f"Unexpected token '{src.current()}'")
    return expr
