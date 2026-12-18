"""Lexical analysis (tokenize) and syntax analysis (parse) for PyCombinator."""

import re

from src.buffer import Buffer
from src.expr import Literal, Name, CallExpr, LambdaExpr

DELIMITERS = ('(', ')', ',', ':')
KEYWORDS = ('lambda', 'fn')

_NUMERAL_RE = re.compile(r'^-?([0-9]+\.?[0-9]*|\.[0-9]+)$')
_IDENT_RE = re.compile(r'^[A-Za-z_][A-Za-z0-9_]*$')


def _is_digit(ch):
    return '0' <= ch <= '9'


def _is_word_char(ch):
    return ch == '_' or ('0' <= ch <= '9') or ('a' <= ch <= 'z') or ('A' <= ch <= 'Z')


def _is_word_start(ch):
    return ch == '_' or ('a' <= ch <= 'z') or ('A' <= ch <= 'Z')


def tokenize(s):
    """Convert a string into a list of tokens.

    Numeral tokens are returned as Python numbers (int or float); every
    other token is returned as a str.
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
        nxt = s[i + 1] if i + 1 < n else ''
        starts_numeral = _is_digit(c) or (
            c in '-.' and nxt != '' and (_is_digit(nxt) or nxt == '.')
        )
        if starts_numeral:
            j = i + 1
            while j < n and _is_word_char(s[j]) or (j < n and s[j] == '.'):
                j += 1
            text = s[i:j]
            if not _NUMERAL_RE.match(text):
                raise SyntaxError(f"'{text}' is not a numeral")
            if '.' in text:
                tokens.append(float(text))
            else:
                tokens.append(int(text))
            i = j
            continue
        if _is_word_start(c):
            j = i + 1
            while j < n and _is_word_char(s[j]):
                j += 1
            tokens.append(s[i:j])
            i = j
            continue
        raise SyntaxError(f"'{c}' is not a token")
    return tokens


def next_token(src: Buffer):
    """Consume and return the next token of the buffer.

    Raises SyntaxError("Incomplete expression") if no tokens remain.
    """
    if not src.has_more():
        raise SyntaxError("Incomplete expression")
    return src.pop()


def _is_number(token):
    return not isinstance(token, str)


def _is_identifier(token):
    return (isinstance(token, str)
            and token not in DELIMITERS
            and token not in KEYWORDS
            and _IDENT_RE.match(token) is not None)


def _expect(src, char):
    token = next_token(src)
    if token != char:
        raise SyntaxError(f"Expected '{char}' but got '{token}'")


def _parse_lambda(src):
    """Parse the rest of a lambda expression after the keyword."""
    parameters = []
    if src.current() == ':':
        src.pop()
    else:
        while True:
            token = next_token(src)
            if not _is_identifier(token):
                raise SyntaxError(f"'{token}' is not a valid parameter name")
            if token in parameters:
                raise SyntaxError(f"Duplicate parameter '{token}'")
            parameters.append(token)
            separator = next_token(src)
            if separator == ':':
                break
            if separator != ',':
                raise SyntaxError(f"Unexpected token '{separator}'")
    body = _parse_expr(src)
    return LambdaExpr(parameters, body)


def _parse_operands(src):
    """Parse call operands; the opening '(' has already been consumed."""
    operands = []
    if src.current() == ')':
        src.pop()
        return operands
    while True:
        operands.append(_parse_expr(src))
        token = next_token(src)
        if token == ')':
            return operands
        if token != ',':
            raise SyntaxError(f"Unexpected token '{token}'")


def _parse_expr(src):
    """Parse one expression from the buffer."""
    token = next_token(src)
    if _is_number(token):
        expr = Literal(token)
    elif token in KEYWORDS:
        expr = _parse_lambda(src)
    elif token == '(':
        expr = _parse_expr(src)
        _expect(src, ')')
    elif _is_identifier(token):
        expr = Name(token)
    else:
        raise SyntaxError(f"Unexpected token '{token}'")

    while src.current() == '(':
        src.pop()
        operands = _parse_operands(src)
        expr = CallExpr(expr, operands)
    return expr


def read(s: str):
    """Tokenize the string and parse exactly one expression from it."""
    tokens = tokenize(s)
    if not tokens:
        raise SyntaxError("Incomplete expression")
    src = Buffer(tokens)
    expr = _parse_expr(src)
    if src.has_more():
        raise SyntaxError(f"Unexpected token '{src.current()}'")
    return expr
