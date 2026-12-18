"""Lexical and syntactic analysis for PyCombinator.

Tokens are Python numbers for numerals and strings for everything else
(identifiers, the keyword 'lambda' and the delimiters '(', ')', ',', ':').
"""

import re

from src.buffer import Buffer
from src.expr import Literal, Name, CallExpr, LambdaExpr

DELIMITERS = ('(', ')', ',', ':')
KEYWORDS = ('lambda',)

_DIGITS = '0123456789'
_NUMERAL_RE = re.compile(r'[+-]?([0-9]+\.?[0-9]*|\.[0-9]+)([eE][+-]?[0-9]+)?')

# A sign may begin a numeral only where an operand is expected.
_OPERAND_START_CONTEXT = ('(', ',', ':', 'lambda')


def _parse_numeral(text):
    """Convert the text of a numeral into an int or float."""
    if _NUMERAL_RE.fullmatch(text) is None:
        raise SyntaxError(f"'{text}' is not a numeral")
    if '.' in text or 'e' in text or 'E' in text:
        return float(text)
    return int(text)


def _sign_allowed(tokens):
    """Return True if a sign at this point may start a signed numeral."""
    if not tokens:
        return True
    prev = tokens[-1]
    if isinstance(prev, str) and prev in _OPERAND_START_CONTEXT:
        return True
    return False


def _starts_numeral(s, i, tokens):
    """Return True if position i starts a numeral."""
    n = len(s)
    ch = s[i]
    if ch in _DIGITS or ch == '.':
        return True
    if ch in '+-':
        if not _sign_allowed(tokens):
            return False
        if i + 1 < n and s[i + 1] in _DIGITS:
            return True
        if i + 2 < n and s[i + 1] == '.' and s[i + 2] in _DIGITS:
            return True
    return False


def tokenize(s):
    """Split a string into tokens.

    Numerals become Python numbers; every other token is a str.
    Whitespace is skipped. Unknown characters raise SyntaxError.
    """
    tokens = []
    i = 0
    n = len(s)
    while i < n:
        ch = s[i]
        if ch.isspace():
            i += 1
            continue
        if ch in DELIMITERS:
            tokens.append(ch)
            i += 1
            continue
        if ch.isalpha() or ch == '_':
            j = i + 1
            while j < n and (s[j].isalnum() or s[j] == '_'):
                j += 1
            tokens.append(s[i:j])
            i = j
            continue
        if _starts_numeral(s, i, tokens):
            j = i + 1
            while j < n:
                c = s[j]
                if c.isalnum() or c in '._':
                    j += 1
                elif c in '+-' and s[j - 1] in 'eE':
                    j += 1
                else:
                    break
            tokens.append(_parse_numeral(s[i:j]))
            i = j
            continue
        raise SyntaxError(f"'{ch}' is not a token")
    return tokens


def next_token(src: Buffer):
    """Consume and return the next token of the buffer (None if exhausted)."""
    return src.pop()


def _expect(src):
    tok = src.pop()
    if tok is None:
        raise SyntaxError("Incomplete expression")
    return tok


def _is_identifier(tok):
    return (
        isinstance(tok, str)
        and tok != ''
        and tok not in KEYWORDS
        and tok not in DELIMITERS
        and (tok[0].isalpha() or tok[0] == '_')
    )


def _read_expr(src):
    tok = src.current()
    if tok is None:
        raise SyntaxError("Incomplete expression")
    if isinstance(tok, str) and tok == 'lambda':
        return _read_lambda(src)
    return _read_call(src)


def _read_lambda(src):
    next_token(src)  # consume 'lambda'
    params = []
    if src.current() != ':':
        while True:
            tok = _expect(src)
            if not _is_identifier(tok):
                raise SyntaxError(f"'{tok}' is not a parameter name")
            if tok in params:
                raise SyntaxError(f"Duplicate parameter '{tok}'")
            params.append(tok)
            if src.current() == ',':
                src.pop()
                continue
            break
    tok = _expect(src)
    if tok != ':':
        raise SyntaxError(f"Expected ':' but got '{tok}'")
    body = _read_expr(src)
    return LambdaExpr(params, body)


def _read_call(src):
    expr = _read_atom(src)
    while src.current() == '(':
        src.pop()
        args = []
        if src.current() == ')':
            src.pop()
        else:
            while True:
                args.append(_read_expr(src))
                tok = _expect(src)
                if tok == ',':
                    continue
                if tok == ')':
                    break
                raise SyntaxError(f"Expected ',' or ')' but got '{tok}'")
        expr = CallExpr(expr, args)
    return expr


def _read_atom(src):
    tok = _expect(src)
    if isinstance(tok, (int, float)):
        return Literal(tok)
    if tok == '(':
        expr = _read_expr(src)
        close = _expect(src)
        if close != ')':
            raise SyntaxError(f"Expected ')' but got '{close}'")
        return expr
    if _is_identifier(tok):
        return Name(tok)
    raise SyntaxError(f"Unexpected '{tok}'")


def read(s: str):
    """Tokenize the string and parse exactly one expression from it."""
    src = Buffer(tokenize(s))
    expr = _read_expr(src)
    if src.has_more():
        raise SyntaxError(f"Unexpected '{src.current()}' after expression")
    return expr
