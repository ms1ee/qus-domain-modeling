"""Lexical analysis (tokenize) and syntax analysis (parsing) for PyCombinator."""

import re
import string

from src.buffer import Buffer
from src.expr import CallExpr, LambdaExpr, Literal, Name

DELIMITERS = {'(', ')', ',', ':'}
KEYWORDS = {'lambda'}
RESERVED = DELIMITERS | KEYWORDS

NUMERAL_RE = re.compile(r'(\d+\.?\d*|\.\d+)([eE][+-]?\d+)?')
DIGITS = set(string.digits)


def _scan_numeral(s, start):
    """Scan a numeral starting at index start. Return (python_number, next_index)."""
    end = start
    n = len(s)
    while end < n:
        c = s[end]
        if c.isalnum() or c in '._':
            end += 1
        elif c in '+-' and end > start and s[end - 1] in 'eE':
            # exponent sign, only valid inside a numeral that has an exponent
            end += 1
        else:
            break
    text = s[start:end]
    if not NUMERAL_RE.fullmatch(text):
        raise SyntaxError(f"'{text}' is not a numeral")
    if '.' in text or 'e' in text or 'E' in text:
        return float(text), end
    return int(text), end


def _is_identifier_char(c):
    return c.isalnum() or c == '_'


def tokenize(s):
    """Convert a source string into a list of tokens.

    Numeral tokens are returned as Python numbers (int or float);
    every other token is returned as a str.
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
        elif ch in DIGITS or ch == '.':
            value, i = _scan_numeral(s, i)
            tokens.append(value)
        elif ch.isalpha() or ch == '_':
            j = i + 1
            while j < n and _is_identifier_char(s[j]):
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
    return src.advance()


def _peek(src):
    return src.current()


def _unexpected(token):
    return SyntaxError(f"Unexpected token '{token}'")


def _is_identifier(token):
    return isinstance(token, str) and token not in RESERVED


def _is_number(token):
    return isinstance(token, (int, float)) and not isinstance(token, bool)


def _parse_args(src):
    """Parse call arguments after the opening parenthesis has been consumed."""
    args = []
    if _peek(src) == ')':
        next_token(src)
        return args
    args.append(_parse_expr(src))
    while True:
        tok = next_token(src)
        if tok == ')':
            return args
        if tok == ',':
            args.append(_parse_expr(src))
            continue
        raise _unexpected(tok)


def _parse_lambda(src):
    """Parse a lambda expression after the 'lambda' keyword has been consumed."""
    params = []
    if _peek(src) == ':':
        next_token(src)
    else:
        while True:
            param = next_token(src)
            if not _is_identifier(param):
                raise _unexpected(param)
            params.append(param)
            sep = next_token(src)
            if sep == ':':
                break
            if sep != ',':
                raise _unexpected(sep)
    body = _parse_expr(src)
    return LambdaExpr(params, body)


def _parse_atom(src):
    """Parse a literal, name, parenthesized expression, or lambda expression."""
    tok = next_token(src)
    if _is_number(tok):
        return Literal(tok)
    if tok == '(':
        expr = _parse_expr(src)
        close = next_token(src)
        if close != ')':
            raise _unexpected(close)
        return expr
    if tok == 'lambda':
        return _parse_lambda(src)
    if _is_identifier(tok):
        return Name(tok)
    raise _unexpected(tok)


def _parse_expr(src):
    """Parse an expression including any trailing call applications."""
    expr = _parse_atom(src)
    while _peek(src) == '(':
        next_token(src)
        operands = _parse_args(src)
        expr = CallExpr(expr, operands)
    return expr


def read(s: str):
    """Tokenize the string and parse one expression from its beginning.

    Any tokens after the first complete expression are ignored.
    """
    src = Buffer(tokenize(s))
    return _parse_expr(src)
