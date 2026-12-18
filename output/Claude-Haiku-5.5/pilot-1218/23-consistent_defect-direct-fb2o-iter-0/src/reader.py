"""Lexical analysis (tokenize) and syntax analysis (parse) for PyCombinator."""

import re

from src.buffer import Buffer
from src.expr import Literal, Name, CallExpr, LambdaExpr

_PUNCTUATION = ('(', ')', ',', ':')
_LAMBDA_KEYWORDS = ('lambda', 'fn')
_NUMERAL_RE = re.compile(r'-?(?:[0-9]+\.?[0-9]*|\.[0-9]+)')


def _is_ident_start(c):
    return ('a' <= c <= 'z') or ('A' <= c <= 'Z') or c == '_'


def _is_ident_char(c):
    return _is_ident_start(c) or ('0' <= c <= '9')


def _is_digit(c):
    return '0' <= c <= '9'


def tokenize(s):
    """Convert a string into a list of tokens.

    Numerals become Python numbers (int or float); every other token is a str.
    """
    tokens = []
    i, n = 0, len(s)
    while i < n:
        c = s[i]
        if c.isspace():
            i += 1
        elif c in _PUNCTUATION:
            tokens.append(c)
            i += 1
        elif _is_ident_start(c):
            j = i + 1
            while j < n and _is_ident_char(s[j]):
                j += 1
            tokens.append(s[i:j])
            i = j
        elif _is_digit(c) or (c in '-.' and i + 1 < n and
                              (_is_digit(s[i + 1]) or s[i + 1] == '.')):
            j = i + 1
            while j < n and (_is_ident_char(s[j]) or s[j] == '.'):
                j += 1
            text = s[i:j]
            if not _NUMERAL_RE.fullmatch(text):
                raise SyntaxError(f"'{text}' is not a numeral")
            if '.' in text:
                tokens.append(float(text))
            else:
                tokens.append(int(text))
            i = j
        else:
            raise SyntaxError(f"'{c}' is not a token")
    return tokens


def next_token(src: Buffer):
    """Consume and return the next token of the buffer."""
    if not src.has_more():
        raise SyntaxError("Incomplete expression")
    return src.pop()


def _is_identifier(tok):
    return (isinstance(tok, str) and tok not in _PUNCTUATION
            and tok not in _LAMBDA_KEYWORDS)


def _is_numeral(tok):
    return isinstance(tok, (int, float)) and not isinstance(tok, bool)


def _expect(src, ch):
    tok = next_token(src)
    if tok != ch:
        raise SyntaxError(f"Expected '{ch}' but got '{tok}'")


def _read_lambda(src):
    """Parse the parameter list and body after the lambda keyword."""
    parameters = []
    if src.current() == ':':
        src.pop()
    else:
        while True:
            tok = next_token(src)
            if not _is_identifier(tok):
                raise SyntaxError(f"Expected parameter name but got '{tok}'")
            if tok in parameters:
                raise SyntaxError(f"Duplicate parameter '{tok}'")
            parameters.append(tok)
            sep = next_token(src)
            if sep == ':':
                break
            if sep != ',':
                raise SyntaxError(f"Expected ',' or ':' but got '{sep}'")
    body = _read_expr(src)
    return LambdaExpr(parameters, body)


def _read_expr(src):
    """Parse one expression, including any trailing call suffixes."""
    tok = next_token(src)
    if _is_numeral(tok):
        expr = Literal(tok)
    elif tok in _LAMBDA_KEYWORDS:
        expr = _read_lambda(src)
    elif tok == '(':
        expr = _read_expr(src)
        _expect(src, ')')
    elif _is_identifier(tok):
        expr = Name(tok)
    else:
        raise SyntaxError(f"Unexpected token '{tok}'")

    while src.current() == '(':
        src.pop()
        operands = []
        if src.current() == ')':
            src.pop()
        else:
            while True:
                operands.append(_read_expr(src))
                sep = next_token(src)
                if sep == ')':
                    break
                if sep != ',':
                    raise SyntaxError(f"Expected ',' or ')' but got '{sep}'")
        expr = CallExpr(expr, operands)
    return expr


def read(s: str):
    """Tokenize the string and parse exactly one expression from it."""
    src = Buffer(tokenize(s))
    expr = _read_expr(src)
    if src.has_more():
        raise SyntaxError(f"Unexpected token '{src.current()}'")
    return expr
