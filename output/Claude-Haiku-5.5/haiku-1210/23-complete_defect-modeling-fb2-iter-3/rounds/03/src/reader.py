"""Lexical analysis and syntax analysis for PyCombinator."""

import re

from src.buffer import Buffer
from src.expr import CallExpr, Expr, LambdaExpr, Literal, Name

DELIMITERS = ('(', ')', ',', ':')
KEYWORDS = ('lambda',)

_NUMERAL_RE = re.compile(
    r'[+-]?(?:[0-9]+\.?[0-9]*|\.[0-9]+)(?:[eE][+-]?[0-9]+)?'
)


def _is_digit(c):
    return '0' <= c <= '9'


def _is_letter(c):
    return c.isascii() and c.isalpha()


def _is_name_char(c):
    return _is_letter(c) or _is_digit(c) or c == '_'


def _is_numeral_char(c):
    return _is_letter(c) or _is_digit(c) or c == '.'


def _numeral_start(s, i, n):
    c = s[i]
    if _is_digit(c) or c == '.':
        return True
    if c in '+-' and i + 1 < n and (_is_digit(s[i + 1]) or s[i + 1] == '.'):
        return True
    return False


def tokenize(s):
    """Split a string into tokens.

    Numerals become Python int/float values; every other token is a str.
    """
    tokens = []
    i, n = 0, len(s)
    while i < n:
        c = s[i]
        if c.isspace():
            i += 1
        elif c in DELIMITERS:
            tokens.append(c)
            i += 1
        elif _numeral_start(s, i, n):
            j = i + 1 if c in '+-' else i
            while j < n:
                ch = s[j]
                if _is_numeral_char(ch):
                    j += 1
                elif ch in '+-' and s[j - 1] in 'eE' and j - 1 > i:
                    j += 1
                else:
                    break
            text = s[i:j]
            if not _NUMERAL_RE.fullmatch(text):
                raise SyntaxError(f"'{text}' is not a numeral")
            if any(ch in text for ch in '.eE'):
                tokens.append(float(text))
            else:
                tokens.append(int(text))
            i = j
        elif _is_letter(c) or c == '_':
            j = i
            while j < n and _is_name_char(s[j]):
                j += 1
            tokens.append(s[i:j])
            i = j
        else:
            raise SyntaxError(f"'{c}' is not a token")
    return tokens


def next_token(src: Buffer):
    """Consume and return the next token; raise if the input is exhausted."""
    if not src.has_more():
        raise SyntaxError("Incomplete expression")
    return src.pop()


def _is_name(tok):
    return (isinstance(tok, str)
            and tok not in KEYWORDS
            and tok not in DELIMITERS)


def _read_lambda(src):
    """Parse the parameters and body after the 'lambda' keyword."""
    params = []
    if src.current() == ':':
        src.pop()
    else:
        while True:
            tok = next_token(src)
            if not _is_name(tok):
                raise SyntaxError(f"'{tok}' is not a valid parameter name")
            params.append(tok)
            sep = next_token(src)
            if sep == ':':
                break
            if sep != ',':
                raise SyntaxError(f"'{sep}' is not ',' or ':'")
    body = _read_expr(src)
    return LambdaExpr(params, body)


def _read_operands(src):
    """Parse call operands after the opening parenthesis."""
    operands = []
    if src.current() == ')':
        src.pop()
        return operands
    while True:
        operands.append(_read_expr(src))
        tok = next_token(src)
        if tok == ')':
            return operands
        if tok != ',':
            raise SyntaxError(f"'{tok}' is not ',' or ')'")


def _read_atom(src):
    """Parse a literal, a name, or a parenthesized expression."""
    tok = next_token(src)
    if isinstance(tok, (int, float)):
        return Literal(tok)
    if tok == '(':
        expr = _read_expr(src)
        closing = next_token(src)
        if closing != ')':
            raise SyntaxError(f"'{closing}' is not ')'")
        return expr
    if _is_name(tok):
        return Name(tok)
    raise SyntaxError(f"'{tok}' cannot start an expression")


def _read_expr(src):
    tok = src.current()
    if tok is None:
        raise SyntaxError("Incomplete expression")
    if tok == 'lambda':
        src.pop()
        return _read_lambda(src)
    expr = _read_atom(src)
    while src.current() == '(':
        src.pop()
        expr = CallExpr(expr, _read_operands(src))
    return expr


def read(s: str) -> Expr:
    """Tokenize the string and parse one expression from it."""
    src = Buffer(tokenize(s))
    if not src.has_more():
        raise SyntaxError("Incomplete expression")
    return _read_expr(src)
