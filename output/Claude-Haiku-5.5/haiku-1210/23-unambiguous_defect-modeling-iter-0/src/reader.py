"""Lexical analysis and parsing of PyCombinator source text."""

import re

from src.buffer import Buffer
from src.expr import CallExpr, LambdaExpr, Literal, Name

DELIMITERS = {'(', ')', ',', ':'}
KEYWORDS = {'lambda'}

_NUMERAL_RE = re.compile(r'(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?')
_NUMERAL_RUN_RE = re.compile(r'[A-Za-z0-9_.]*')
_IDENT_RE = re.compile(r'[A-Za-z_][A-Za-z0-9_]*')


def _is_digit(ch):
    return '0' <= ch <= '9'


def _syntax_error(message, position):
    """Create a SyntaxError carrying the 0-based character position."""
    err = SyntaxError(message)
    err.offset = position + 1
    return err


def tokenize(s):
    """Convert source text into a list of tokens.

    Numerals become Python numbers; every other token is a str.
    """
    tokens = []
    i = 0
    n = len(s)
    while i < n:
        ch = s[i]
        if ch.isspace():
            i += 1
        elif ch in DELIMITERS:
            tokens.append(ch)
            i += 1
        elif _is_digit(ch) or (ch == '.' and i + 1 < n and _is_digit(s[i + 1])):
            m = _NUMERAL_RE.match(s, i)
            end = m.end()
            run = _NUMERAL_RUN_RE.match(s, i)
            if run.end() != end:
                raise _syntax_error(f"'{run.group()}' is not a numeral", i)
            text = m.group()
            if any(c in text for c in '.eE'):
                tokens.append(float(text))
            else:
                tokens.append(int(text))
            i = end
        else:
            m = _IDENT_RE.match(s, i)
            if m:
                tokens.append(m.group())
                i = m.end()
            else:
                raise _syntax_error(f"'{ch}' is not a token", i)
    return tokens


def next_token(src):
    """Consume and return the next token from the buffer."""
    if not src.has_more():
        raise SyntaxError("Incomplete expression")
    return src.pop()


def _is_identifier(token):
    return isinstance(token, str) and token not in DELIMITERS and token not in KEYWORDS


def _expect(src, expected):
    token = next_token(src)
    if token != expected:
        raise SyntaxError(f"Unexpected token '{token}'")


def _read_operands(src):
    """Read call operands after an opening parenthesis has been consumed."""
    operands = []
    if src.current() == ')':
        src.pop()
        return operands
    while True:
        operands.append(_read_expr(src))
        token = next_token(src)
        if token == ')':
            return operands
        if token == ',':
            continue
        raise SyntaxError(f"Unexpected token '{token}'")


def _read_lambda(src):
    """Read a lambda expression after the 'lambda' keyword has been consumed."""
    params = []
    if src.current() == ':':
        src.pop()
    else:
        while True:
            token = next_token(src)
            if not _is_identifier(token):
                raise SyntaxError(f"Unexpected token '{token}'")
            if token in params:
                raise SyntaxError(f"Duplicate parameter '{token}'")
            params.append(token)
            token = next_token(src)
            if token == ':':
                break
            if token != ',':
                raise SyntaxError(f"Unexpected token '{token}'")
    body = _read_expr(src)
    return LambdaExpr(params, body)


def _read_expr(src):
    """Parse one expression from the buffer."""
    token = next_token(src)
    if token == 'lambda':
        expr = _read_lambda(src)
    elif token == '(':
        expr = _read_expr(src)
        _expect(src, ')')
    elif isinstance(token, (int, float)):
        expr = Literal(token)
    elif isinstance(token, str) and (token in DELIMITERS or token in KEYWORDS):
        raise SyntaxError(f"Unexpected token '{token}'")
    else:
        expr = Name(token)

    while src.current() == '(':
        src.pop()
        operands = _read_operands(src)
        expr = CallExpr(expr, operands)
    return expr


def read(s):
    """Tokenize the string and parse exactly one expression from it."""
    src = Buffer(tokenize(s))
    expr = _read_expr(src)
    if src.has_more():
        raise SyntaxError(f"Unexpected token '{src.current()}'")
    return expr
