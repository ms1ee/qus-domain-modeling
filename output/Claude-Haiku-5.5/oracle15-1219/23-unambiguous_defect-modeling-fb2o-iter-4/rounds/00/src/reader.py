"""Lexical analysis and parsing for PyCombinator.

Grammar:
    expr     := 'lambda' [param (',' param)*] ':' expr
              | call
    call     := atom ( '(' [expr (',' expr)*] ')' )*
    atom     := NUMBER | NAME | '(' expr ')'
"""

import re

from src.buffer import Buffer
from src.expr import Literal, Name, CallExpr, LambdaExpr

DELIMITERS = ('(', ')', ',', ':')
KEYWORD_LAMBDA = 'lambda'
DIGITS = '0123456789'
NUMERAL_PATTERN = re.compile(r'[0-9]+\.?[0-9]*|\.[0-9]+')


def _is_identifier(token):
    """Return True if token is a name-like string (keywords included)."""
    return (isinstance(token, str)
            and token not in DELIMITERS
            and (token[0].isalpha() or token[0] == '_'))


def tokenize(s):
    """Split the source string into tokens.

    Numerals become Python int/float values; every other token is a str.
    Raises SyntaxError for illegal characters or malformed numerals.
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
        elif c in DIGITS or c == '.':
            j = i
            while j < n and (s[j].isalnum() or s[j] == '.'):
                j += 1
            text = s[i:j]
            if not NUMERAL_PATTERN.fullmatch(text):
                raise SyntaxError(f"'{text}' is not a numeral")
            if '.' in text:
                tokens.append(float(text))
            else:
                tokens.append(int(text))
            i = j
        elif c.isalpha() or c == '_':
            j = i
            while j < n and (s[j].isalnum() or s[j] == '_'):
                j += 1
            tokens.append(s[i:j])
            i = j
        else:
            raise SyntaxError(f"'{c}' is not a token")
    return tokens


def next_token(src):
    """Consume and return the next token of the buffer.

    Raises SyntaxError if the input ends before the expression is complete.
    """
    if not src.more_tokens():
        raise SyntaxError("Incomplete expression")
    return src.pop()


def read(s):
    """Tokenize the string and parse exactly one expression from it."""
    src = Buffer(tokenize(s))
    expr = _parse_expr(src)
    if src.more_tokens():
        raise SyntaxError(f"Unexpected token '{src.current()}'")
    return expr


def _parse_expr(src):
    if src.current() == KEYWORD_LAMBDA:
        src.pop()
        params = []
        if src.current() != ':':
            params.append(_parse_parameter(src))
            while src.current() == ',':
                src.pop()
                params.append(_parse_parameter(src))
        tok = next_token(src)
        if tok != ':':
            raise SyntaxError(f"Expected ':' but got '{tok}'")
        body = _parse_expr(src)
        return LambdaExpr(params, body)
    return _parse_call(src)


def _parse_parameter(src):
    tok = next_token(src)
    if not _is_identifier(tok) or tok == KEYWORD_LAMBDA:
        raise SyntaxError(f"'{tok}' is not a parameter name")
    return tok


def _parse_call(src):
    expr = _parse_atom(src)
    while src.current() == '(':
        src.pop()
        operands = []
        if src.current() != ')':
            operands.append(_parse_expr(src))
            while src.current() == ',':
                src.pop()
                operands.append(_parse_expr(src))
        close = next_token(src)
        if close != ')':
            raise SyntaxError(f"Expected ')' but got '{close}'")
        expr = CallExpr(expr, operands)
    return expr


def _parse_atom(src):
    tok = next_token(src)
    if isinstance(tok, (int, float)):
        return Literal(tok)
    if tok == '(':
        expr = _parse_expr(src)
        close = next_token(src)
        if close != ')':
            raise SyntaxError(f"Expected ')' but got '{close}'")
        return expr
    if _is_identifier(tok) and tok != KEYWORD_LAMBDA:
        return Name(tok)
    raise SyntaxError(f"Unexpected token '{tok}'")
