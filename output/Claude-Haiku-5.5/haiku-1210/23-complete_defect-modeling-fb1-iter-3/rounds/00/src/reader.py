"""Lexical and syntactic analysis for PyCombinator."""

from src.buffer import Buffer
from src.expr import Literal, Name, CallExpr, LambdaExpr

DELIMITERS = ('(', ')', ',', ':')
KEYWORDS = ('lambda',)


def _is_digit(c):
    return '0' <= c <= '9'


def _is_ascii_letter(c):
    return ('a' <= c <= 'z') or ('A' <= c <= 'Z')


def _parse_numeral(text):
    """Convert numeral text to a Python int or float."""
    try:
        return int(text)
    except ValueError:
        pass
    try:
        return float(text)
    except ValueError:
        raise SyntaxError(f"'{text}' is not a numeral")


def tokenize(s):
    """Split a string into tokens.

    Numerals become Python numbers; every other token is a str.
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
        elif _is_digit(c):
            j = i
            while j < n and (_is_digit(s[j]) or _is_ascii_letter(s[j]) or s[j] == '.'):
                j += 1
            tokens.append(_parse_numeral(s[i:j]))
            i = j
        elif _is_ascii_letter(c) or c == '_':
            j = i
            while j < n and (_is_digit(s[j]) or _is_ascii_letter(s[j]) or s[j] == '_'):
                j += 1
            tokens.append(s[i:j])
            i = j
        else:
            raise SyntaxError(f"'{c}' is not a token")
    return tokens


def next_token(src: Buffer):
    """Consume and return the next token of the buffer."""
    if not src.has_more():
        raise SyntaxError("Incomplete expression")
    return src.pop()


def _unexpected(tok):
    return f"Unexpected token '{tok}'"


def _is_numeral(tok):
    return isinstance(tok, (int, float)) and not isinstance(tok, bool)


def _is_identifier(tok):
    return isinstance(tok, str) and tok.isidentifier() and tok not in KEYWORDS


def _expect(buf, expected):
    tok = next_token(buf)
    if tok != expected:
        raise SyntaxError(_unexpected(tok))


def _read_operands(buf):
    """Read call operands; the opening '(' has already been consumed."""
    operands = []
    if buf.has_more() and buf.current() == ')':
        next_token(buf)
        return operands
    while True:
        operands.append(_read_expr(buf))
        tok = next_token(buf)
        if tok == ')':
            return operands
        if tok != ',':
            raise SyntaxError(_unexpected(tok))


def _read_lambda(buf):
    """Read a lambda expression; the 'lambda' keyword has already been consumed."""
    params = []
    if buf.has_more() and buf.current() != ':':
        while True:
            name = next_token(buf)
            if not _is_identifier(name):
                raise SyntaxError(_unexpected(name))
            params.append(name)
            if buf.has_more() and buf.current() == ',':
                next_token(buf)
                continue
            break
    _expect(buf, ':')
    body = _read_expr(buf)
    return LambdaExpr(params, body)


def _read_atom(buf):
    tok = next_token(buf)
    if _is_numeral(tok):
        return Literal(tok)
    if tok == '(':
        expr = _read_expr(buf)
        _expect(buf, ')')
        return expr
    if tok == 'lambda':
        return _read_lambda(buf)
    if _is_identifier(tok):
        return Name(tok)
    raise SyntaxError(_unexpected(tok))


def _read_expr(buf):
    expr = _read_atom(buf)
    while buf.has_more() and buf.current() == '(':
        next_token(buf)
        expr = CallExpr(expr, _read_operands(buf))
    return expr


def read(s):
    """Tokenize the string and parse exactly one expression from it."""
    buf = Buffer(tokenize(s))
    if not buf.has_more():
        raise SyntaxError("Incomplete expression")
    expr = _read_expr(buf)
    if buf.has_more():
        raise SyntaxError(_unexpected(buf.current()))
    return expr
