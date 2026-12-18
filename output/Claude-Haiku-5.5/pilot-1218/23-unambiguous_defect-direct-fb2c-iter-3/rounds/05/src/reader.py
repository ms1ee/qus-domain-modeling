"""Lexical and syntax analysis for PyCombinator."""

import string

from src.buffer import Buffer
from src.expr import Literal, Name, CallExpr, LambdaExpr


DELIMITERS = ('(', ')', ',', ':')
SYMBOLS = '+-*/%'
TWO_CHAR_OPERATORS = ('**', '//')
OPERATOR_TOKENS = frozenset(['+', '-', '*', '/', '%', '**', '//'])
DIGITS = frozenset(string.digits)
NUMERAL_CHARS = frozenset(string.ascii_letters + string.digits + '._')
IDENT_START = frozenset(string.ascii_letters + '_')
IDENT_CHARS = frozenset(string.ascii_letters + string.digits + '_')
KEYWORD_LAMBDA = 'lambda'
PREFIXED_RADIX = ('0x', '0o', '0b')


def _parse_numeral(text):
    body = text.lstrip('+-')
    if body[:2].lower() in PREFIXED_RADIX:
        try:
            return int(text, 0)
        except ValueError:
            raise SyntaxError(f"'{text}' is not a numeral") from None
    try:
        return int(text)
    except ValueError:
        pass
    try:
        return float(text)
    except ValueError:
        raise SyntaxError(f"'{text}' is not a numeral") from None


def _scan_numeral(s, begin):
    """Return the end index of a numeral whose body starts at begin."""
    n = len(s)
    j = begin
    while j < n:
        ch = s[j]
        if ch in NUMERAL_CHARS:
            j += 1
        elif ch in '+-' and j > begin and s[j - 1] in 'eE' and not s[begin:j].lower().startswith(('0x', '0o', '0b')):
            j += 1
        else:
            break
    return j


def _ends_value(tokens):
    """Return True if the last token ends a value (so a following '-' is binary)."""
    if not tokens:
        return False
    last = tokens[-1]
    if isinstance(last, (int, float)):
        return True
    if last == ')':
        return True
    if last in DELIMITERS or last in OPERATOR_TOKENS or last == KEYWORD_LAMBDA:
        return False
    return True


def _is_numeral_start(s, i):
    n = len(s)
    if i >= n:
        return False
    c = s[i]
    if c in DIGITS:
        return True
    return c == '.' and i + 1 < n and s[i + 1] in DIGITS


def tokenize(s):
    """Convert a string into a list of tokens.

    Numeral tokens are Python numbers; every other token is a str.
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
        elif s.startswith('**', i) or s.startswith('//', i):
            tokens.append(s[i:i + 2])
            i += 2
        elif c == '-' and _is_numeral_start(s, i + 1) and not _ends_value(tokens):
            j = _scan_numeral(s, i + 1)
            tokens.append(_parse_numeral(s[i:j]))
            i = j
        elif c in SYMBOLS:
            tokens.append(c)
            i += 1
        elif _is_numeral_start(s, i):
            j = _scan_numeral(s, i)
            tokens.append(_parse_numeral(s[i:j]))
            i = j
        elif c in IDENT_START:
            j = i
            while j < n and s[j] in IDENT_CHARS:
                j += 1
            tokens.append(s[i:j])
            i = j
        else:
            raise SyntaxError(f"'{c}' is not a token")
    return tokens


def _unexpected(tok):
    return SyntaxError(f"Unexpected token '{tok}'")


def _expect(src, expected):
    tok = src.current()
    if tok is None:
        raise SyntaxError("Incomplete expression")
    if tok != expected:
        raise SyntaxError(f"Expected '{expected}' but found '{tok}'")
    src.pop()


def _peek(src, offset=1):
    idx = src.index + offset
    if idx < len(src.tokens):
        return src.tokens[idx]
    return None


def _is_parameter(tok):
    return isinstance(tok, str) and tok.isidentifier() and tok != KEYWORD_LAMBDA


def _read_lambda(src):
    src.pop()  # 'lambda'
    parameters = []
    if src.current() != ':':
        while True:
            tok = src.current()
            if tok is None:
                raise SyntaxError("Incomplete expression")
            if not _is_parameter(tok):
                raise SyntaxError(f"'{tok}' is not a valid parameter name")
            parameters.append(tok)
            src.pop()
            if src.current() == ',':
                src.pop()
                continue
            break
    _expect(src, ':')
    body = next_token(src)
    return LambdaExpr(parameters, body)


def _read_operands(src):
    operands = []
    if src.current() == ')':
        src.pop()
        return operands
    while True:
        operands.append(next_token(src))
        tok = src.current()
        if tok is None:
            raise SyntaxError("Incomplete expression")
        if tok == ',':
            src.pop()
            continue
        if tok == ')':
            src.pop()
            return operands
        raise _unexpected(tok)


def _read_atom(src):
    tok = src.current()
    if tok is None:
        raise SyntaxError("Incomplete expression")
    if isinstance(tok, (int, float)):
        src.pop()
        return Literal(tok)
    if tok == '(':
        src.pop()
        expr = next_token(src)
        _expect(src, ')')
        return expr
    if tok == KEYWORD_LAMBDA:
        return _read_lambda(src)
    if tok in DELIMITERS:
        raise _unexpected(tok)
    src.pop()
    return Name(tok)


def _parse_postfix(src):
    """Parse an atom followed by any number of call suffixes."""
    expr = _read_atom(src)
    while src.current() == '(':
        src.pop()
        operands = _read_operands(src)
        expr = CallExpr(expr, operands)
    return expr


def _parse_factor(src):
    """Parse unary minus, primary expressions and the power operator."""
    if src.current() == '-' and _peek(src) != '(':
        src.pop()
        operand = _parse_factor(src)
        return CallExpr(Name('neg'), [operand])
    base = _parse_postfix(src)
    if src.current() == '**':
        src.pop()
        exponent = _parse_factor(src)
        return CallExpr(Name('**'), [base, exponent])
    return base


def _parse_term(src):
    """Parse multiplicative operators: * / // %."""
    left = _parse_factor(src)
    while src.current() in ('*', '/', '//', '%'):
        op = src.pop()
        right = _parse_factor(src)
        left = CallExpr(Name(op), [left, right])
    return left


def _parse_expr(src):
    """Parse additive operators: + -."""
    left = _parse_term(src)
    while src.current() in ('+', '-'):
        op = src.pop()
        right = _parse_term(src)
        left = CallExpr(Name(op), [left, right])
    return left


def next_token(src):
    """Parse one expression from the buffer, consuming its tokens.

    Handles literals, names, parenthesized expressions, lambda expressions,
    call expressions, and infix arithmetic operators.
    """
    return _parse_expr(src)


def read(s):
    """Tokenize the string and parse exactly one expression from it."""
    buf = Buffer(tokenize(s))
    expr = next_token(buf)
    if buf.has_more():
        raise _unexpected(buf.current())
    return expr
