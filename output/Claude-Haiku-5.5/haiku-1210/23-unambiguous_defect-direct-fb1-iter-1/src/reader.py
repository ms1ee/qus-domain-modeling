"""Lexer and parser for PyCombinator."""

import string

from src.buffer import Buffer
from src.expr import Literal, Name, CallExpr, LambdaExpr

WHITESPACE = " \t\r\n\f\v"
DELIMITERS = "(),:"
OPERATOR_CHARS = "+-*/%"
SIGN_CHARS = "+-"
DIGITS = "0123456789"
LETTERS = string.ascii_letters + "_"
EXPONENT_CHARS = DIGITS + "._eE"
KEYWORDS = ("lambda",)


def _error(message, position=None):
    err = SyntaxError(message)
    err.position = position
    return err


def _is_digit(c):
    return c is not None and c in DIGITS


def _is_letter(c):
    return c is not None and c in LETTERS


def _is_alnum(c):
    return _is_letter(c) or _is_digit(c)


def _looks_like_exponent(chars):
    body = chars[1:] if chars and chars[0] in SIGN_CHARS else chars
    return all(ch in EXPONENT_CHARS for ch in body)


def _read_numeral(src):
    start = src.index
    chars = []
    if src.current() is not None and src.current() in SIGN_CHARS:
        chars.append(src.pop())
    while src.has_more():
        c = src.current()
        if _is_alnum(c) or c in "._":
            chars.append(src.pop())
        elif c in SIGN_CHARS and chars and chars[-1] in "eE" and _looks_like_exponent(chars):
            chars.append(src.pop())
        else:
            break
    text = ''.join(chars)
    try:
        return int(text)
    except ValueError:
        pass
    try:
        return float(text)
    except ValueError:
        raise _error("'%s' is not a numeral" % text, start)


def _read_identifier(src):
    chars = []
    while src.has_more() and (_is_alnum(src.current()) or src.current() == '_'):
        chars.append(src.pop())
    return ''.join(chars)


def next_token(src):
    """Read the next token from a character Buffer. Return None at end of input."""
    while src.has_more() and src.current() in WHITESPACE:
        src.pop()
    if not src.has_more():
        return None
    start = src.index
    c = src.current()
    if c in SIGN_CHARS and (_is_digit(src.peek()) or
                            (src.peek() == '.' and _is_digit(src.peek(2)))):
        return _read_numeral(src)
    if c in DELIMITERS or c in OPERATOR_CHARS:
        return src.pop()
    if _is_digit(c) or (c == '.' and _is_digit(src.peek())):
        return _read_numeral(src)
    if _is_letter(c):
        return _read_identifier(src)
    raise _error("'%s' is not a token" % c, start)


def tokenize(s):
    """Convert a string into a list of tokens."""
    src = Buffer(s)
    tokens = []
    while True:
        token = next_token(src)
        if token is None:
            break
        tokens.append(token)
    return tokens


def _is_identifier(token):
    return (isinstance(token, str) and token not in KEYWORDS
            and _is_letter(token[0]))


def _is_name(token):
    return _is_identifier(token) or (isinstance(token, str) and token in OPERATOR_CHARS)


def _incomplete():
    return SyntaxError("Incomplete expression")


def _expect(buf, expected):
    token = buf.current()
    if token is None:
        raise _incomplete()
    if token != expected:
        raise SyntaxError("Expected '%s' but got '%s'" % (expected, token))
    buf.pop()


def _parse_expr(buf):
    token = buf.current()
    if token is None:
        raise _incomplete()
    if token == 'lambda':
        return _parse_lambda(buf)
    return _parse_call(buf)


def _parse_lambda(buf):
    buf.pop()  # 'lambda'
    parameters = []
    token = buf.current()
    if token is None:
        raise _incomplete()
    if token != ':':
        while True:
            token = buf.current()
            if token is None:
                raise _incomplete()
            if not _is_identifier(token):
                raise SyntaxError("Expected parameter name but got '%s'" % (token,))
            if token in parameters:
                raise SyntaxError("Duplicate parameter name '%s'" % token)
            parameters.append(token)
            buf.pop()
            token = buf.current()
            if token == ',':
                buf.pop()
                continue
            break
    _expect(buf, ':')
    body = _parse_expr(buf)
    return LambdaExpr(parameters, body)


def _parse_call(buf):
    expr = _parse_atom(buf)
    while buf.current() == '(':
        buf.pop()
        operands = []
        token = buf.current()
        if token is None:
            raise _incomplete()
        if token == ')':
            buf.pop()
        else:
            while True:
                operands.append(_parse_expr(buf))
                token = buf.current()
                if token is None:
                    raise _incomplete()
                if token == ',':
                    buf.pop()
                    continue
                if token == ')':
                    buf.pop()
                    break
                raise SyntaxError("Expected ',' or ')' but got '%s'" % (token,))
        expr = CallExpr(expr, operands)
    return expr


def _parse_atom(buf):
    token = buf.current()
    if token is None:
        raise _incomplete()
    if isinstance(token, (int, float)):
        buf.pop()
        return Literal(token)
    if token == '(':
        buf.pop()
        expr = _parse_expr(buf)
        _expect(buf, ')')
        return expr
    if _is_name(token):
        buf.pop()
        return Name(token)
    raise SyntaxError("Unexpected token '%s'" % (token,))


def _parse_first(s):
    """Tokenize s and parse the first expression. Return (expr, buffer)."""
    tokens = tokenize(s)
    buf = Buffer(tokens)
    if not buf.has_more():
        raise SyntaxError("Incomplete expression")
    expr = _parse_expr(buf)
    return expr, buf


def read(s):
    """Tokenize the string and parse one expression from it."""
    expr, _ = _parse_first(s)
    return expr


def read_strict(s):
    """Like read, but also reject any tokens after the first complete expression."""
    expr, buf = _parse_first(s)
    if buf.has_more():
        raise SyntaxError("Unexpected token '%s' after complete expression" % (buf.current(),))
    return expr
