"""Lexical analysis and syntax analysis for PyCombinator.

Grammar (informal):
    expr    := primary ( '(' [ expr { ',' expr } ] ')' )*
    primary := NUMBER | NAME | '(' expr ')' | 'lambda' [ NAME { ',' NAME } ] ':' expr
"""

from src.buffer import Buffer
from src.expr import Literal, Name, CallExpr, LambdaExpr

_DELIMITERS = ('(', ')', ',', ':')
_KEYWORDS = ('lambda',)


def _is_digit(c):
    return '0' <= c <= '9'


def _is_ident_start(c):
    return ('a' <= c <= 'z') or ('A' <= c <= 'Z') or c == '_'


def _is_ident_part(c):
    return _is_ident_start(c) or _is_digit(c)


def _is_numeral_part(c):
    return _is_ident_part(c) or c == '.'


def _parse_numeral(text):
    """Convert numeral text to a Python int or float, or raise SyntaxError."""
    if '_' in text:
        raise SyntaxError(f"'{text}' is not a numeral")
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

    Numerals become Python numbers (int or float); every other token is a str.
    """
    tokens = []
    i = 0
    n = len(s)
    while i < n:
        c = s[i]
        if c.isspace():
            i += 1
            continue
        if c in '(),:':
            tokens.append(c)
            i += 1
            continue
        if _is_ident_start(c):
            j = i + 1
            while j < n and _is_ident_part(s[j]):
                j += 1
            tokens.append(s[i:j])
            i = j
            continue
        if _is_digit(c) or c == '.' or c == '-':
            if c == '-':
                nxt = s[i + 1] if i + 1 < n else ''
                if not (nxt and (_is_digit(nxt) or nxt == '.')):
                    raise SyntaxError(f"'{c}' is not a token")
            j = i + 1
            while j < n:
                ch = s[j]
                if _is_numeral_part(ch):
                    j += 1
                elif ch in '+-' and s[j - 1] in 'eE':
                    j += 1
                else:
                    break
            text = s[i:j]
            tokens.append(_parse_numeral(text))
            i = j
            continue
        raise SyntaxError(f"'{c}' is not a token")
    return tokens


def next_token(src: Buffer):
    """Return the next token from the buffer and advance past it (None at end)."""
    tok = src.current()
    if src.has_more():
        src.pop()
    return tok


def _peek(src):
    return src.current()


def _is_number(tok):
    return isinstance(tok, (int, float)) and not isinstance(tok, bool)


def _is_name(tok):
    return isinstance(tok, str) and tok not in _DELIMITERS and tok not in _KEYWORDS


def _expect(src, expected):
    tok = next_token(src)
    if tok is None:
        raise SyntaxError("Incomplete expression")
    if tok != expected:
        raise SyntaxError(f"Unexpected token '{tok}', expected '{expected}'")


def _parse_lambda(src):
    params = []
    tok = _peek(src)
    if tok is None:
        raise SyntaxError("Incomplete expression")
    if tok != ':':
        while True:
            name = next_token(src)
            if name is None:
                raise SyntaxError("Incomplete expression")
            if not _is_name(name):
                raise SyntaxError(f"Unexpected token '{name}'")
            params.append(name)
            if _peek(src) == ',':
                next_token(src)
                continue
            break
    _expect(src, ':')
    body = _parse_expr(src)
    return LambdaExpr(params, body)


def _parse_primary(src):
    tok = next_token(src)
    if tok is None:
        raise SyntaxError("Incomplete expression")
    if _is_number(tok):
        return Literal(tok)
    if tok == 'lambda':
        return _parse_lambda(src)
    if tok == '(':
        expr = _parse_expr(src)
        _expect(src, ')')
        return expr
    if _is_name(tok):
        return Name(tok)
    raise SyntaxError(f"Unexpected token '{tok}'")


def _parse_expr(src):
    expr = _parse_primary(src)
    while _peek(src) == '(':
        next_token(src)
        operands = []
        if _peek(src) != ')':
            while True:
                operands.append(_parse_expr(src))
                if _peek(src) == ',':
                    next_token(src)
                    continue
                break
        _expect(src, ')')
        expr = CallExpr(expr, operands)
    return expr


def read(s: str):
    """Tokenize the string and parse exactly one expression from it."""
    src = Buffer(tokenize(s))
    if not src.has_more():
        raise SyntaxError("Incomplete expression")
    expr = _parse_expr(src)
    if src.has_more():
        raise SyntaxError(f"Unexpected token '{src.current()}'")
    return expr
