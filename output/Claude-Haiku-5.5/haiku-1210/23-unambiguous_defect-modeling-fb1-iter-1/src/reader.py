"""Lexical and syntactic analysis for PyCombinator."""

import re

from src.buffer import Buffer
from src.expr import CallExpr, LambdaExpr, Literal, Name

DELIMITERS = ('(', ')', ',', ':')
KEYWORDS = ('lambda',)

_DIGITS = '0123456789'

_INT_RE = re.compile(r'[0-9]+')
_FLOAT_RE = re.compile(r'(?:[0-9]+\.[0-9]*|\.[0-9]+|[0-9]+)(?:[eE][+-]?[0-9]+)?')
_HEX_RE = re.compile(r'0[xX][0-9a-fA-F]+')
_OCT_RE = re.compile(r'0[oO][0-7]+')
_BIN_RE = re.compile(r'0[bB][01]+')


def _is_ident_start(ch):
    return ch == '_' or ch.isalpha()


def _is_ident_char(ch):
    return ch == '_' or ch.isalnum()


def _is_numeral_char(ch):
    return ch == '.' or (ch.isascii() and ch.isalnum())


def _numeral(text, display=None):
    """Convert numeral text into a Python number, or raise SyntaxError."""
    shown = text if display is None else display
    if _INT_RE.fullmatch(text):
        return int(text)
    if _FLOAT_RE.fullmatch(text):
        return float(text)
    if _HEX_RE.fullmatch(text):
        return int(text[2:], 16)
    if _OCT_RE.fullmatch(text):
        return int(text[2:], 8)
    if _BIN_RE.fullmatch(text):
        return int(text[2:], 2)
    raise SyntaxError(f"'{shown}' is not a numeral")


def tokenize(s):
    """Split source text into tokens.

    Numerals become Python numbers; every other token becomes a str.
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
        elif _is_ident_start(ch):
            j = i + 1
            while j < n and _is_ident_char(s[j]):
                j += 1
            tokens.append(s[i:j])
            i = j
        elif _is_signed_numeral_start(s, i, tokens):
            start = i
            sign = s[i]
            i += 1
            j = _scan_numeral(s, i)
            value = _numeral(s[i:j], display=s[start:j])
            tokens.append(-value if sign == '-' else value)
            i = j
        elif ch in _DIGITS or (ch == '.' and i + 1 < n and s[i + 1] in _DIGITS):
            j = _scan_numeral(s, i)
            tokens.append(_numeral(s[i:j]))
            i = j
        else:
            raise SyntaxError(f"'{ch}' is not a token")
    return tokens


def _is_signed_numeral_start(s, i, tokens):
    """True if position i starts a signed numeral in a prefix (operand-start) position."""
    if s[i] not in '+-':
        return False
    n = len(s)
    if i + 1 >= n:
        return False
    nxt = s[i + 1]
    digit_follows = nxt in _DIGITS or (
        nxt == '.' and i + 2 < n and s[i + 2] in _DIGITS)
    if not digit_follows:
        return False
    if not tokens:
        return True
    prev = tokens[-1]
    return isinstance(prev, str) and prev in ('(', ',', ':')


def _scan_numeral(s, i):
    """Return the end index of the numeral text starting at index i."""
    n = len(s)
    j = i
    while j < n:
        c = s[j]
        if _is_numeral_char(c):
            j += 1
        elif (c in '+-' and j > i and s[j - 1] in 'eE'
              and not s[i:j].lower().startswith('0x')
              and j + 1 < n and s[j + 1] in _DIGITS):
            j += 1
        else:
            break
    return j


def next_token(src):
    """Return the next token from the buffer and advance, or None at the end."""
    return src.pop()


def _is_number(tok):
    return isinstance(tok, (int, float))


def _is_name(tok):
    return isinstance(tok, str) and tok not in DELIMITERS and tok not in KEYWORDS


def _expect(buf, symbol):
    tok = buf.pop()
    if tok is None:
        raise SyntaxError("Incomplete expression")
    if tok != symbol:
        raise SyntaxError(f"Unexpected token '{tok}', expected '{symbol}'")


def _parse_lambda(buf):
    """Parse the parameter list and body after the 'lambda' keyword."""
    params = []
    if buf.current() != ':':
        while True:
            tok = buf.pop()
            if tok is None:
                raise SyntaxError("Incomplete expression")
            if not _is_name(tok):
                raise SyntaxError(f"Unexpected token '{tok}' in parameter list")
            if tok in params:
                raise SyntaxError(f"Duplicate parameter '{tok}'")
            params.append(tok)
            if buf.current() == ',':
                buf.pop()
                continue
            break
    _expect(buf, ':')
    body = _parse_expr(buf)
    return LambdaExpr(params, body)


def _parse_operands(buf):
    """Parse call operands after an opening parenthesis (consumes the closing one)."""
    operands = []
    if buf.current() == ')':
        buf.pop()
        return operands
    while True:
        operands.append(_parse_expr(buf))
        tok = buf.pop()
        if tok is None:
            raise SyntaxError("Incomplete expression")
        if tok == ')':
            return operands
        if tok != ',':
            raise SyntaxError(f"Unexpected token '{tok}', expected ',' or ')'")


def _parse_expr(buf):
    tok = buf.pop()
    if tok is None:
        raise SyntaxError("Incomplete expression")
    if tok == 'lambda':
        return _parse_lambda(buf)
    if _is_number(tok):
        expr = Literal(tok)
    elif _is_name(tok):
        expr = Name(tok)
    elif tok == '(':
        expr = _parse_expr(buf)
        _expect(buf, ')')
    else:
        raise SyntaxError(f"Unexpected token '{tok}'")
    while buf.current() == '(':
        buf.pop()
        operands = _parse_operands(buf)
        expr = CallExpr(expr, operands)
    return expr


def read(s):
    """Tokenize the string and parse one expression from it."""
    buf = Buffer(tokenize(s))
    return _parse_expr(buf)


def parse_source(s):
    """Tokenize and parse exactly one expression; leftover tokens are an error."""
    buf = Buffer(tokenize(s))
    expr = _parse_expr(buf)
    if buf.has_more():
        raise SyntaxError(f"Unexpected token '{buf.current()}'")
    return expr
