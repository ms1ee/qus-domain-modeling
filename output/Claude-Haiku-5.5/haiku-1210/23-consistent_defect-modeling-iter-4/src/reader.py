"""Lexical analysis and syntax analysis for PyCombinator.

Grammar (informal):

    expr      := primary ( '(' [ expr ( ',' expr )* ] ')' )*
    primary   := NUMBER
               | NAME
               | '(' expr ')'
               | ('fn' | 'lambda') [ NAME ( ',' NAME )* ] ':' expr
"""

import re

from src.buffer import Buffer
from src.expr import CallExpr, Literal, LambdaExpr, Name

DELIMITERS = ('(', ')', ',', ':')
KEYWORDS = ('lambda', 'fn')

_NUMERAL_RE = re.compile(r'-?(?:\d+(?:\.\d*)?|\.\d+)')


def _to_number(word):
    """Convert a validated numeral string to a Python int or float."""
    if '.' in word:
        return float(word)
    return int(word)


def tokenize(s):
    """Split source text into tokens.

    Numerals become Python numbers (int or float); every other token is
    returned as a str (delimiters, keywords and identifiers).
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
        elif ch.isdigit() or ch in '-.':
            j = i + 1
            while j < n and (s[j].isalnum() or s[j] in '._-'):
                j += 1
            word = s[i:j]
            if not _NUMERAL_RE.fullmatch(word):
                raise SyntaxError(f"'{word}' is not a numeral")
            tokens.append(_to_number(word))
            i = j
        elif ch.isalpha() or ch == '_':
            j = i + 1
            while j < n and (s[j].isalnum() or s[j] == '_'):
                j += 1
            tokens.append(s[i:j])
            i = j
        else:
            raise SyntaxError(f"'{ch}' is not a token")
    return tokens


def next_token(src: Buffer):
    """Consume and return the next token from the buffer.

    Raises SyntaxError("Incomplete expression") if no tokens remain.
    """
    if not src.has_more():
        raise SyntaxError("Incomplete expression")
    return src.pop()


def _is_number(token):
    return isinstance(token, (int, float)) and not isinstance(token, bool)


def _is_identifier(token):
    if not isinstance(token, str) or not token:
        return False
    if token in DELIMITERS or token in KEYWORDS:
        return False
    return token[0].isalpha() or token[0] == '_'


def _expect(src, expected):
    token = next_token(src)
    if token != expected:
        raise SyntaxError(f"Unexpected token '{token}'")


def _parse_lambda(src):
    """Parse the parameter list and body after the 'fn'/'lambda' keyword."""
    parameters = []
    if src.current() != ':':
        while True:
            name = next_token(src)
            if not _is_identifier(name):
                raise SyntaxError(f"Unexpected token '{name}'")
            parameters.append(name)
            if src.has_more() and src.current() == ',':
                src.pop()
                continue
            break
    _expect(src, ':')
    body = _parse_expr(src)
    return LambdaExpr(parameters, body)


def _parse_operands(src):
    """Parse call arguments; the opening '(' has already been consumed."""
    operands = []
    if src.current() == ')':
        src.pop()
        return operands
    while True:
        operands.append(_parse_expr(src))
        token = next_token(src)
        if token == ')':
            return operands
        if token == ',':
            continue
        raise SyntaxError(f"Unexpected token '{token}'")


def _parse_expr(src):
    token = next_token(src)
    if _is_number(token):
        expr = Literal(token)
    elif isinstance(token, str) and token == '(':
        expr = _parse_expr(src)
        _expect(src, ')')
    elif isinstance(token, str) and token in KEYWORDS:
        expr = _parse_lambda(src)
    elif _is_identifier(token):
        expr = Name(token)
    else:
        raise SyntaxError(f"Unexpected token '{token}'")

    while src.has_more() and isinstance(src.current(), str) and src.current() == '(':
        src.pop()
        operands = _parse_operands(src)
        expr = CallExpr(expr, operands)
    return expr


def read(s: str):
    """Tokenize the string and parse exactly one expression from it."""
    tokens = tokenize(s)
    src = Buffer(tokens)
    expr = _parse_expr(src)
    if src.has_more():
        raise SyntaxError(f"Unexpected token '{src.current()}'")
    return expr
