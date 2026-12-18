"""Lexical analysis (tokenize) and syntax analysis (parse) for PyCombinator."""

import re

from src.buffer import Buffer
from src.expr import Literal, Name, CallExpr, LambdaExpr

DELIMITERS = ('(', ')', ',', ':')
KEYWORDS = ('lambda',)
OPERATOR_CHARS = '+-*/%'
OPERATORS = ('+', '-', '*', '/', '//', '%', '**')
INCOMPLETE_MESSAGE = "Incomplete expression"

NUMERAL_PATTERN = re.compile(
    r'[+-]?(?:[0-9]+\.?[0-9]*|\.[0-9]+)(?:[eE][+-]?[0-9]+)?'
)


def _is_digit(c):
    return '0' <= c <= '9'


def _is_ident_start(c):
    return c == '_' or ('a' <= c <= 'z') or ('A' <= c <= 'Z')


def _is_ident_char(c):
    return _is_ident_start(c) or _is_digit(c)


def _starts_number(s, k):
    n = len(s)
    if k >= n:
        return False
    if _is_digit(s[k]):
        return True
    return s[k] == '.' and k + 1 < n and _is_digit(s[k + 1])


def _scan_numeral(s, start):
    """Return the end index of the maximal run of numeral-like characters from start."""
    j = start
    n = len(s)
    while j < n:
        ch = s[j]
        if _is_ident_char(ch) or ch == '.':
            j += 1
        elif ch in '+-' and s[j - 1] in 'eE':
            j += 1
        else:
            break
    return j


def _is_word(tok):
    return (isinstance(tok, str) and tok != '' and _is_ident_start(tok[0])
            and tok not in KEYWORDS)


def _prev_is_value(tokens):
    """Return True if the last token ends an operand (so a following sign is binary)."""
    if not tokens:
        return False
    prev = tokens[-1]
    if isinstance(prev, (int, float)):
        return True
    if prev == ')':
        return True
    return _is_word(prev)


def tokenize(s):
    """Convert string s into a list of tokens.

    Numeral tokens are Python int/float values; every other token is a str.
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

        # Determine whether a numeral starts here (possibly with a leading sign).
        if c in '+-' and _starts_number(s, i + 1) and not _prev_is_value(tokens):
            body = i + 1
            numeric = True
        elif _starts_number(s, i):
            body = i
            numeric = True
        else:
            body = i
            numeric = False

        if numeric:
            j = _scan_numeral(s, body)
            text = s[i:j]
            if not NUMERAL_PATTERN.fullmatch(text):
                raise SyntaxError(f"'{text}' is not a numeral")
            if any(ch in text for ch in '.eE'):
                tokens.append(float(text))
            else:
                tokens.append(int(text))
            i = j
            continue

        if _is_ident_start(c):
            j = i + 1
            while j < n and _is_ident_char(s[j]):
                j += 1
            tokens.append(s[i:j])
            i = j
            continue

        if c in '*/' and i + 1 < n and s[i + 1] == c:
            tokens.append(c + c)
            i += 2
            continue

        if c in OPERATOR_CHARS:
            tokens.append(c)
            i += 1
            continue

        raise SyntaxError(f"'{c}' is not a token")
    return tokens


def next_token(src):
    """Consume and return the next token of Buffer src.

    Raises SyntaxError("Incomplete expression") if no tokens remain.
    """
    token = src.current()
    if token is None:
        raise SyntaxError(INCOMPLETE_MESSAGE)
    src.pop()
    return token


def _is_token(tok, value):
    return isinstance(tok, str) and tok == value


def _is_identifier(tok):
    if isinstance(tok, str) and tok in OPERATORS:
        return True
    return _is_word(tok)


def _parse_expr(src):
    """expr := primary ( '(' operands ')' )*"""
    expr = _parse_primary(src)
    while _is_token(src.current(), '('):
        src.pop()
        expr = CallExpr(expr, _parse_operands(src))
    return expr


def _parse_primary(src):
    token = next_token(src)
    if isinstance(token, (int, float)):
        return Literal(token)
    if _is_token(token, 'lambda'):
        return _parse_lambda(src)
    if _is_token(token, '('):
        expr = _parse_expr(src)
        closing = next_token(src)
        if not _is_token(closing, ')'):
            raise SyntaxError(f"Expected ')' but got '{closing}'")
        return expr
    if _is_identifier(token):
        return Name(token)
    raise SyntaxError(f"Unexpected token '{token}'")


def _parse_lambda(src):
    """lambda [name (',' name)*] ':' expr"""
    params = []
    if not _is_token(src.current(), ':'):
        while True:
            token = next_token(src)
            if not _is_word(token):
                raise SyntaxError(f"Expected parameter name but got '{token}'")
            if token in params:
                raise SyntaxError(f"Duplicate parameter name '{token}'")
            params.append(token)
            if _is_token(src.current(), ','):
                src.pop()
                continue
            break
    closing = next_token(src)
    if not _is_token(closing, ':'):
        raise SyntaxError(f"Expected ':' but got '{closing}'")
    body = _parse_expr(src)
    return LambdaExpr(params, body)


def _parse_operands(src):
    """Parse call operands after '(' up to and including the matching ')'."""
    operands = []
    if _is_token(src.current(), ')'):
        src.pop()
        return operands
    while True:
        operands.append(_parse_expr(src))
        token = next_token(src)
        if _is_token(token, ')'):
            return operands
        if _is_token(token, ','):
            continue
        raise SyntaxError(f"Expected ',' or ')' but got '{token}'")


def read(s):
    """Tokenize string s and parse exactly one expression from it."""
    src = Buffer(tokenize(s))
    expr = _parse_expr(src)
    if src.has_more():
        raise SyntaxError(f"Unexpected token '{src.current()}'")
    return expr
