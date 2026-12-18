"""Lexical and syntactic analysis for PyCombinator.

tokenize() turns source text into a list of tokens. Numerals become Python
numbers; every other token is a string. read() tokenizes the text and parses
exactly one expression from it.
"""

import re

from src.buffer import Buffer
from src.expr import Literal, Name, CallExpr, LambdaExpr

_DELIMITERS = ('(', ')', ',', ':')
_KEYWORD = 'lambda'

_NUMERAL_RE = re.compile(
    r'[+-]?(?:[0-9]+\.?[0-9]*|\.[0-9]+)(?:[eE][+-]?[0-9]+)?',
    re.ASCII,
)


def _parse_numeral(text: str):
    """Convert numeral text to int or float, or raise SyntaxError."""
    if not _NUMERAL_RE.fullmatch(text):
        raise SyntaxError(f"'{text}' is not a numeral")
    if any(ch in text for ch in '.eE'):
        return float(text)
    return int(text)


def _is_digit(ch):
    return ch is not None and '0' <= ch <= '9'


def next_token(src: Buffer):
    """Read the next token from the buffer.

    Returns an int/float for numerals, a str for other tokens, or None when
    the buffer is exhausted. Whitespace is skipped.
    """
    while src.has_more() and src.current().isspace():
        src.pop()
    if not src.has_more():
        return None

    char = src.current()

    # Numeral: optional sign, then a digit, or '.' followed by a digit.
    starts_numeral = False
    if _is_digit(char):
        starts_numeral = True
    elif char == '.' and _is_digit(src.peek()):
        starts_numeral = True
    elif char in '+-':
        nxt = src.peek()
        if _is_digit(nxt) or (nxt == '.' and _is_digit(src.peek(2))):
            starts_numeral = True

    if starts_numeral:
        start = src.position
        src.pop()  # first char (sign, digit or '.')
        while src.has_more():
            cur = src.current()
            if cur.isalnum() or cur in '._':
                src.pop()
            elif cur in '+-' and src.source[src.position - 1] in 'eE':
                src.pop()
            else:
                break
        text = src.source[start:src.position]
        return _parse_numeral(text)

    if char in _DELIMITERS:
        src.pop()
        return char

    if char.isalpha() or char == '_':
        start = src.position
        while src.has_more() and (src.current().isalnum() or src.current() == '_'):
            src.pop()
        return src.source[start:src.position]

    raise SyntaxError(f"'{char}' is not a token")


def tokenize(s: str) -> list:
    """Convert a source string into a list of tokens."""
    src = Buffer(s)
    tokens = []
    while True:
        token = next_token(src)
        if token is None:
            break
        tokens.append(token)
    return tokens


def _is_number(tok) -> bool:
    return isinstance(tok, (int, float)) and not isinstance(tok, bool)


def _is_name(tok) -> bool:
    if not isinstance(tok, str) or not tok:
        return False
    if tok == _KEYWORD or tok in _DELIMITERS:
        return False
    return tok[0].isalpha() or tok[0] == '_'


def _expect(tokens, i, delimiter):
    """Consume the given delimiter at index i and return the next index."""
    if i >= len(tokens):
        raise SyntaxError("Incomplete expression")
    if tokens[i] != delimiter:
        raise SyntaxError(f"Unexpected token '{tokens[i]}'")
    return i + 1


def _parse_operands(tokens, i):
    """Parse call operands after an opening '(' (index i points past it)."""
    n = len(tokens)
    operands = []
    if i < n and tokens[i] == ')':
        return operands, i + 1
    while True:
        operand, i = _parse_expr(tokens, i)
        operands.append(operand)
        if i >= n:
            raise SyntaxError("Incomplete expression")
        if tokens[i] == ',':
            i += 1
            continue
        if tokens[i] == ')':
            return operands, i + 1
        raise SyntaxError(f"Unexpected token '{tokens[i]}'")


def _parse_lambda(tokens, i):
    """Parse 'lambda [params]: body' starting at the 'lambda' keyword."""
    n = len(tokens)
    i += 1  # skip 'lambda'
    parameters = []
    if i < n and _is_name(tokens[i]):
        parameters.append(tokens[i])
        i += 1
        while i < n and tokens[i] == ',':
            i += 1
            if i >= n:
                raise SyntaxError("Incomplete expression")
            if not _is_name(tokens[i]):
                raise SyntaxError(f"Unexpected token '{tokens[i]}'")
            parameters.append(tokens[i])
            i += 1
    i = _expect(tokens, i, ':')
    body, i = _parse_expr(tokens, i)
    return LambdaExpr(parameters, body), i


def _parse_expr(tokens, i):
    """Parse one expression starting at index i.

    Returns a tuple (expr, next_index).
    """
    n = len(tokens)
    if i >= n:
        raise SyntaxError("Incomplete expression")

    tok = tokens[i]
    if _is_number(tok):
        expr = Literal(tok)
        i += 1
    elif tok == _KEYWORD:
        expr, i = _parse_lambda(tokens, i)
    elif tok == '(':
        expr, i = _parse_expr(tokens, i + 1)
        i = _expect(tokens, i, ')')
    elif _is_name(tok):
        expr = Name(tok)
        i += 1
    else:
        raise SyntaxError(f"Unexpected token '{tok}'")

    # Postfix call expressions: f(...)(...)...
    while i < n and tokens[i] == '(':
        operands, i = _parse_operands(tokens, i + 1)
        expr = CallExpr(expr, operands)

    return expr, i


def read(s: str):
    """Tokenize the string and parse exactly one expression from it."""
    tokens = tokenize(s)
    if not tokens:
        raise SyntaxError("Incomplete expression")
    expr, i = _parse_expr(tokens, 0)
    if i < len(tokens):
        raise SyntaxError(f"Unexpected token '{tokens[i]}'")
    return expr
