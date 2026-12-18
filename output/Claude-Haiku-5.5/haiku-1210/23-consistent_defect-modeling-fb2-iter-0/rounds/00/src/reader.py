"""Lexical analysis (tokenize) and syntactic analysis (read) for PyCombinator."""
import re

from src.buffer import Buffer
from src.expr import Literal, Name, CallExpr, LambdaExpr

DELIMITERS = ('(', ')', ',', ':')
KEYWORDS = ('lambda', 'fn')

_IDENT_RE = re.compile(r'[A-Za-z_][A-Za-z0-9_]*')
_INT_RE = re.compile(r'-?[0-9]+')
_FLOAT_RE = re.compile(r'-?(?:[0-9]+\.[0-9]*|\.[0-9]+)')


def _parse_numeral(text):
    """Return the Python number for text, or None if it is malformed."""
    if _INT_RE.fullmatch(text):
        return int(text)
    if _FLOAT_RE.fullmatch(text):
        return float(text)
    return None


def tokenize(s):
    """Split the string s into tokens.

    Numerals become Python numbers; every other token becomes a str.
    Whitespace is skipped.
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
        elif _IDENT_RE.match(s, i):
            m = _IDENT_RE.match(s, i)
            tokens.append(m.group())
            i = m.end()
        elif ('0' <= c <= '9') or c in '-.':
            j = i + 1
            while j < n and s[j].isascii() and (s[j].isalnum() or s[j] == '.'):
                j += 1
            text = s[i:j]
            value = _parse_numeral(text)
            if value is None:
                raise SyntaxError(f"'{text}' is not a numeral")
            tokens.append(value)
            i = j
        else:
            raise SyntaxError(f"'{c}' is not a token")
    return tokens


def next_token(src: Buffer):
    """Consume and return the next token of src.

    Raises SyntaxError("Incomplete expression") if no tokens remain.
    """
    tok = src.current()
    if tok is None:
        raise SyntaxError("Incomplete expression")
    src.pop()
    return tok


def _is_numeral(tok):
    return isinstance(tok, (int, float)) and not isinstance(tok, bool)


def _is_identifier(tok):
    return (isinstance(tok, str)
            and _IDENT_RE.fullmatch(tok) is not None
            and tok not in KEYWORDS)


def _parse_expr(src):
    """expr := primary ( '(' args ')' )*"""
    expr = _parse_primary(src)
    while src.current() == '(':
        src.pop()
        operands = _parse_args(src)
        expr = CallExpr(expr, operands)
    return expr


def _parse_args(src):
    """Parse call arguments after '(' up to and including ')'."""
    operands = []
    if src.current() == ')':
        src.pop()
        return operands
    while True:
        operands.append(_parse_expr(src))
        tok = next_token(src)
        if tok == ')':
            break
        if tok != ',':
            raise SyntaxError(f"Unexpected token '{tok}'")
    return operands


def _parse_primary(src):
    """primary := numeral | name | '(' expr ')' | lambda"""
    tok = next_token(src)
    if _is_numeral(tok):
        return Literal(tok)
    if isinstance(tok, str) and tok in KEYWORDS:
        return _parse_lambda(src)
    if tok == '(':
        expr = _parse_expr(src)
        closing = next_token(src)
        if closing != ')':
            raise SyntaxError(f"Unexpected token '{closing}', expected ')'")
        return expr
    if _is_identifier(tok):
        return Name(tok)
    raise SyntaxError(f"Unexpected token '{tok}'")


def _parse_lambda(src):
    """lambda := ('lambda' | 'fn') [param (',' param)*] ':' expr"""
    params = []
    if src.current() == ':':
        src.pop()
    else:
        while True:
            name = next_token(src)
            if not _is_identifier(name):
                raise SyntaxError(f"'{name}' is not a parameter name")
            params.append(name)
            sep = next_token(src)
            if sep == ':':
                break
            if sep != ',':
                raise SyntaxError(f"Unexpected token '{sep}'")
    body = _parse_expr(src)
    return LambdaExpr(params, body)


def read(s: str):
    """Tokenize s and parse exactly one expression from it."""
    src = Buffer(tokenize(s))
    expr = _parse_expr(src)
    if src.current() is not None:
        raise SyntaxError(f"Unexpected token '{src.current()}' after expression")
    return expr
