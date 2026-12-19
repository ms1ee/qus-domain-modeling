"""Lexer and parser for PyCombinator source text."""

from src.buffer import Buffer
from src.expr import Literal, Name, CallExpr, LambdaExpr

DELIMITERS = ('(', ')', ',', ':')
OPERATORS = ('+', '-', '*', '/', '//', '%', '**')
KEYWORD = 'lambda'
INCOMPLETE = "Incomplete expression"


def _is_digit(c):
    return '0' <= c <= '9'


def _is_ident_start(c):
    return c == '_' or ('a' <= c <= 'z') or ('A' <= c <= 'Z')


def _is_ident_part(c):
    return _is_ident_start(c) or _is_digit(c)


def _parse_numeral(text):
    """Convert numeral text to int or float, or raise SyntaxError.

    Supports decimal integers, hexadecimal/octal/binary integers with
    0x/0o/0b prefixes, underscores between digits, and floats with
    optional exponents.
    """
    try:
        return int(text, 0)
    except ValueError:
        pass
    try:
        return int(text, 10)
    except ValueError:
        pass
    try:
        return float(text)
    except ValueError:
        raise SyntaxError(f"'{text}' is not a numeral") from None


def _starts_numeral(s, j):
    n = len(s)
    if j >= n:
        return False
    if _is_digit(s[j]):
        return True
    return s[j] == '.' and j + 1 < n and _is_digit(s[j + 1])


def _scan_numeral(s, start):
    """Return the end index of a numeral whose first body char is at start."""
    n = len(s)
    j = start + 1
    while j < n:
        ch = s[j]
        if _is_ident_part(ch) or ch == '.':
            j += 1
        elif ch in '+-' and s[j - 1] in 'eE' and not s[start:j].lower().startswith('0x'):
            j += 1
        else:
            break
    return j


def _is_value_end(prev):
    """True if the previous token can end an operand (so a sign is binary)."""
    if prev is None:
        return False
    if isinstance(prev, (int, float)):
        return True
    if prev == ')':
        return True
    return prev not in DELIMITERS and prev not in OPERATORS and prev != KEYWORD


def tokenize(s):
    """Split source text into tokens.

    Numerals become Python numbers; every other token becomes a str.
    """
    tokens = []
    i = 0
    n = len(s)
    while i < n:
        c = s[i]
        prev = tokens[-1] if tokens else None
        if c.isspace():
            i += 1
        elif c in DELIMITERS:
            tokens.append(c)
            i += 1
        elif _starts_numeral(s, i):
            end = _scan_numeral(s, i)
            tokens.append(_parse_numeral(s[i:end]))
            i = end
        elif c in '+-' and _starts_numeral(s, i + 1) and not _is_value_end(prev):
            end = _scan_numeral(s, i + 1)
            tokens.append(_parse_numeral(s[i:end]))
            i = end
        elif s.startswith('**', i):
            tokens.append('**')
            i += 2
        elif s.startswith('//', i):
            tokens.append('//')
            i += 2
        elif c in '+-*/%':
            tokens.append(c)
            i += 1
        elif _is_ident_start(c):
            start = i
            i += 1
            while i < n and _is_ident_part(s[i]):
                i += 1
            tokens.append(s[start:i])
        else:
            raise SyntaxError(f"'{c}' is not a token")
    return tokens


def next_token(src):
    """Consume and return the next token of the buffer.

    Raises SyntaxError("Incomplete expression") if no tokens remain.
    """
    return src.advance()


def _expect(src, expected):
    token = next_token(src)
    if token != expected:
        raise SyntaxError(f"Unexpected token '{token}'")


def _read_name(src):
    token = next_token(src)
    if (not isinstance(token, str) or token in DELIMITERS
            or token in OPERATORS or token == KEYWORD):
        raise SyntaxError(f"Unexpected token '{token}'")
    return token


def _read_lambda(src):
    parameters = []
    if src.has_more() and src.current() != ':':
        parameters.append(_read_name(src))
        while src.has_more() and src.current() == ',':
            next_token(src)
            name = _read_name(src)
            if name in parameters:
                raise SyntaxError(f"Duplicate parameter '{name}'")
            parameters.append(name)
    _expect(src, ':')
    body = read_expr(src)
    return LambdaExpr(parameters, body)


def _read_primary(src):
    token = next_token(src)
    if isinstance(token, (int, float)):
        return Literal(token)
    if token == '(':
        expr = read_expr(src)
        _expect(src, ')')
        return expr
    if token == KEYWORD:
        return _read_lambda(src)
    if token in DELIMITERS or token in OPERATORS:
        raise SyntaxError(f"Unexpected token '{token}'")
    return Name(token)


def _read_postfix(src):
    expr = _read_primary(src)
    while src.has_more() and src.current() == '(':
        next_token(src)
        operands = []
        if not (src.has_more() and src.current() == ')'):
            operands.append(read_expr(src))
            while src.has_more() and src.current() == ',':
                next_token(src)
                operands.append(read_expr(src))
        _expect(src, ')')
        expr = CallExpr(expr, operands)
    return expr


def _read_power(src):
    base = _read_postfix(src)
    if src.has_more() and src.current() == '**':
        next_token(src)
        exponent = _read_unary(src)
        return CallExpr(Name('**'), [base, exponent])
    return base


def _read_unary(src):
    if src.has_more() and src.current() == '-':
        next_token(src)
        return CallExpr(Name('-'), [_read_unary(src)])
    if src.has_more() and src.current() == '+':
        next_token(src)
        return _read_unary(src)
    return _read_power(src)


def _read_product(src):
    expr = _read_unary(src)
    while src.has_more() and src.current() in ('*', '/', '//', '%'):
        op = next_token(src)
        right = _read_unary(src)
        expr = CallExpr(Name(op), [expr, right])
    return expr


def _read_sum(src):
    expr = _read_product(src)
    while src.has_more() and src.current() in ('+', '-'):
        op = next_token(src)
        right = _read_product(src)
        expr = CallExpr(Name(op), [expr, right])
    return expr


def read_expr(src):
    """Parse one expression from the buffer."""
    return _read_sum(src)


def read(s):
    """Tokenize the string and parse exactly one expression from it."""
    src = Buffer(tokenize(s))
    if not src.has_more():
        raise SyntaxError(INCOMPLETE)
    expr = read_expr(src)
    if src.has_more():
        raise SyntaxError(f"Unexpected token '{src.current()}'")
    return expr
