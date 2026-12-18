"""Lexical and syntax analysis for PyCombinator.

Grammar:
    expr      := primary ( '(' [ expr ( ',' expr )* ] ')' )*
    primary   := NUMBER | NAME | '(' expr ')' | 'lambda' [ params ] ':' expr
    params    := NAME ( ',' NAME )*
"""

from src.buffer import Buffer
from src.expr import Literal, Name, CallExpr, LambdaExpr

DELIMITERS = ('(', ')', ',', ':')
KEYWORDS = ('lambda',)


def _is_identifier_start(ch):
    return ch.isalpha() or ch == '_'


def _is_identifier_part(ch):
    return ch.isalnum() or ch == '_'


def _numeral_start(s, i):
    """Return True if a numeral begins at position i of s."""
    n = len(s)
    if s[i] == '-':
        i += 1
        if i >= n:
            return False
    if s[i].isdigit():
        return True
    return s[i] == '.' and i + 1 < n and s[i + 1].isdigit()


def _scan_numeral(s, i):
    """Return the end index of the numeral text starting at i."""
    n = len(s)
    j = i + 1 if s[i] == '-' else i
    while j < n:
        c = s[j]
        if c.isalnum() or c in '._':
            j += 1
        elif c in '+-' and s[j - 1] in 'eE':
            j += 1
        else:
            break
    return j


def _parse_numeral(text):
    try:
        return int(text)
    except ValueError:
        pass
    try:
        return float(text)
    except ValueError:
        raise SyntaxError(f"'{text}' is not a numeral")


def tokenize(s):
    """Convert a string into a list of tokens.

    Numeral tokens are Python numbers; every other token is a str.
    """
    tokens = []
    i = 0
    n = len(s)
    while i < n:
        ch = s[i]
        if ch.isspace():
            i += 1
            continue
        if ch in DELIMITERS:
            tokens.append(ch)
            i += 1
            continue
        if _numeral_start(s, i):
            j = _scan_numeral(s, i)
            tokens.append(_parse_numeral(s[i:j]))
            i = j
            continue
        if _is_identifier_start(ch):
            j = i + 1
            while j < n and _is_identifier_part(s[j]):
                j += 1
            tokens.append(s[i:j])
            i = j
            continue
        raise SyntaxError(f"'{ch}' is not a token")
    return tokens


def next_token(src: Buffer):
    """Consume and return the next token of the buffer.

    Raises SyntaxError("Incomplete expression") if no tokens remain.
    """
    token = src.pop()
    if token is None:
        raise SyntaxError("Incomplete expression")
    return token


def _is_name(token):
    return (
        isinstance(token, str)
        and token not in DELIMITERS
        and token not in KEYWORDS
        and len(token) > 0
        and _is_identifier_start(token[0])
    )


def _unexpected(token):
    return SyntaxError(f"Unexpected token '{token}'")


def _read_expr(src):
    expr = _read_primary(src)
    while src.current() == '(':
        src.pop()
        operands = _read_operands(src)
        expr = CallExpr(expr, operands)
    return expr


def _read_operands(src):
    """Read call operands; the opening parenthesis is already consumed."""
    operands = []
    if src.current() == ')':
        src.pop()
        return operands
    while True:
        operands.append(_read_expr(src))
        token = next_token(src)
        if token == ')':
            return operands
        if token != ',':
            raise _unexpected(token)


def _read_primary(src):
    token = next_token(src)
    if isinstance(token, (int, float)):
        return Literal(token)
    if token == '(':
        expr = _read_expr(src)
        closing = next_token(src)
        if closing != ')':
            raise _unexpected(closing)
        return expr
    if token == 'lambda':
        return _read_lambda(src)
    if _is_name(token):
        return Name(token)
    raise _unexpected(token)


def _read_lambda(src):
    params = []
    token = next_token(src)
    if token != ':':
        while True:
            if not _is_name(token):
                raise _unexpected(token)
            params.append(token)
            token = next_token(src)
            if token == ':':
                break
            if token != ',':
                raise _unexpected(token)
            token = next_token(src)
    body = _read_expr(src)
    return LambdaExpr(params, body)


def read(s: str):
    """Tokenize the string and parse exactly one expression from it."""
    src = Buffer(tokenize(s))
    expr = _read_expr(src)
    if src.has_more():
        raise _unexpected(src.current())
    return expr
