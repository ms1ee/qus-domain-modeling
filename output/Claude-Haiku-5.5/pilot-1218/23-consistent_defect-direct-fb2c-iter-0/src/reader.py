"""Lexical analysis (tokenize) and syntax analysis (read) for PyCombinator.

Grammar:

    expr       := primary ( '(' [expr (',' expr)*] ')' )*     -- calls, postfix
    primary    := NUMBER
                | NAME
                | '(' expr ')'
                | lambda-form
    lambda-form := 'lambda' ( '(' [NAME (',' NAME)*] ')' | [NAME (',' NAME)*] ) ':' expr

Examples:
    add(1, 2)
    mul(add(1, 2), 3)
    lambda(x, y): add(x, y)
    lambda: 1
    (lambda(x): mul(x, x))(4)
"""
import re

from src.buffer import Buffer
from src.expr import Literal, Name, CallExpr, LambdaExpr

DELIMITERS = ('(', ')', ',', ':')
KEYWORDS = ('lambda',)

DIGITS = '0123456789'
IDENT_START = 'abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ_'
IDENT_CHARS = IDENT_START + DIGITS

_NUMERAL_RE = re.compile(r'-?[0-9]+(\.[0-9]+)?')


def _is_space(c):
    return c is not None and c.isspace()


def _is_digit(c):
    return c is not None and c in DIGITS


def _is_numeral_char(c):
    return c is not None and (c in IDENT_CHARS or c == '.')


def next_token(src):
    """Read the next token from a character Buffer.

    Whitespace is skipped. Returns the token (a Python number for numerals,
    a str for everything else), or None if only whitespace (or nothing) was
    left in the buffer.
    """
    while _is_space(src.current()):
        src.remove_front()
    ch = src.current()
    if ch is None:
        return None

    if ch in DELIMITERS:
        src.remove_front()
        return ch

    if _is_digit(ch) or (ch == '-' and _is_digit(src.peek(1))):
        chars = []
        if ch == '-':
            chars.append(src.remove_front())
        while _is_numeral_char(src.current()):
            chars.append(src.remove_front())
        text = ''.join(chars)
        if _NUMERAL_RE.fullmatch(text):
            if '.' in text:
                return float(text)
            return int(text)
        raise SyntaxError(f"'{text}' is not a numeral")

    if ch == '-':
        raise SyntaxError("'-' is not a token")

    if ch in IDENT_START:
        chars = []
        while src.current() is not None and src.current() in IDENT_CHARS:
            chars.append(src.remove_front())
        return ''.join(chars)

    raise SyntaxError(f"'{ch}' is not a token")


def tokenize(s):
    """Convert a string into a list of tokens."""
    src = Buffer(s)
    tokens = []
    while True:
        tok = next_token(src)
        if tok is None:
            break
        tokens.append(tok)
    return tokens


def _is_number_token(tok):
    return isinstance(tok, (int, float))


def _is_identifier(tok):
    return (isinstance(tok, str)
            and tok != ''
            and tok not in KEYWORDS
            and tok[0] in IDENT_START
            and all(c in IDENT_CHARS for c in tok))


def _expect(src, ch):
    tok = src.current()
    if tok is None:
        raise SyntaxError("Incomplete expression")
    if tok != ch:
        raise SyntaxError(f"Unexpected token '{tok}', expected '{ch}'")
    src.remove_front()


def _parse_params(src, closer):
    """Parse comma-separated parameter names up to (not including) `closer`."""
    params = []
    if src.current() == closer:
        return params
    while True:
        tok = src.current()
        if tok is None:
            raise SyntaxError("Incomplete expression")
        if not _is_identifier(tok):
            raise SyntaxError(f"Unexpected token '{tok}' in parameter list")
        params.append(tok)
        src.remove_front()
        tok = src.current()
        if tok is None:
            raise SyntaxError("Incomplete expression")
        if tok == ',':
            src.remove_front()
            continue
        if tok == closer:
            return params
        raise SyntaxError(f"Unexpected token '{tok}' in parameter list")


def _parse_lambda(src):
    """Parse a lambda form; the current token is 'lambda'."""
    src.remove_front()  # consume 'lambda'
    if src.current() == '(':
        src.remove_front()
        params = _parse_params(src, ')')
        src.remove_front()  # consume ')'
    else:
        params = _parse_params(src, ':')
    _expect(src, ':')
    body = _parse_expr(src)
    return LambdaExpr(params, body)


def _parse_call_args(src):
    """Parse call arguments; the opening '(' has already been consumed."""
    args = []
    if src.current() == ')':
        src.remove_front()
        return args
    while True:
        args.append(_parse_expr(src))
        tok = src.current()
        if tok is None:
            raise SyntaxError("Incomplete expression")
        if tok == ',':
            src.remove_front()
            continue
        if tok == ')':
            src.remove_front()
            return args
        raise SyntaxError(f"Unexpected token '{tok}' in argument list")


def _parse_primary(src):
    tok = src.current()
    if tok is None:
        raise SyntaxError("Incomplete expression")

    if _is_number_token(tok):
        src.remove_front()
        return Literal(tok)

    if tok == 'lambda':
        return _parse_lambda(src)

    if tok == '(':
        src.remove_front()
        expr = _parse_expr(src)
        _expect(src, ')')
        return expr

    if _is_identifier(tok):
        src.remove_front()
        return Name(tok)

    raise SyntaxError(f"Unexpected token '{tok}'")


def _parse_expr(src):
    expr = _parse_primary(src)
    while src.current() == '(':
        src.remove_front()
        args = _parse_call_args(src)
        expr = CallExpr(expr, args)
    return expr


def read(s):
    """Tokenize the string and parse exactly one expression from it."""
    src = Buffer(tokenize(s))
    expr = _parse_expr(src)
    if src.current() is not None:
        raise SyntaxError(f"Unexpected token '{src.current()}' after expression")
    return expr
