"""Lexical analysis (tokenize) and syntax analysis (read) for PyCombinator.

Grammar (prefix notation):

    expr     := NUMBER
              | NAME
              | lambda-form
              | '(' lambda-form ')'            -- grouping of a lambda value
              | '(' expr expr* ')'             -- call expression

    lambda-form := 'lambda' [NAME (',' NAME)*] ':' expr

A lambda body is a single expression, so a lambda that is used with
arguments must be parenthesized, e.g. ((lambda x: (add x 1)) 2).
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


def _parse_lambda(src):
    """Parse `lambda [params]: body`; the current token is 'lambda'."""
    src.remove_front()  # consume 'lambda'
    params = []
    while True:
        tok = src.current()
        if tok is None:
            raise SyntaxError("Incomplete expression")
        if tok == ':':
            break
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
        if tok == ':':
            break
        raise SyntaxError(f"Unexpected token '{tok}' in parameter list")
    src.remove_front()  # consume ':'
    body = _parse_expr(src)
    return LambdaExpr(params, body)


def _expect_close(src):
    tok = src.current()
    if tok is None:
        raise SyntaxError("Incomplete expression")
    if tok != ')':
        raise SyntaxError(f"Unexpected token '{tok}', expected ')'")
    src.remove_front()


def _parse_expr(src):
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
        if src.current() == 'lambda':
            expr = _parse_lambda(src)
            _expect_close(src)
            return expr
        operator = _parse_expr(src)
        operands = []
        while True:
            nxt = src.current()
            if nxt is None:
                raise SyntaxError("Incomplete expression")
            if nxt == ')':
                src.remove_front()
                return CallExpr(operator, operands)
            operands.append(_parse_expr(src))

    if _is_identifier(tok):
        src.remove_front()
        return Name(tok)

    raise SyntaxError(f"Unexpected token '{tok}'")


def read(s):
    """Tokenize the string and parse exactly one expression from it."""
    src = Buffer(tokenize(s))
    expr = _parse_expr(src)
    if src.current() is not None:
        raise SyntaxError(f"Unexpected token '{src.current()}' after expression")
    return expr
