"""Lexical analysis (tokenize) and syntax analysis (parse) for PyCombinator."""

from src.buffer import Buffer
from src.expr import Literal, Name, CallExpr, LambdaExpr

DELIMITERS = ('(', ')', ',', ':')
KEYWORDS = ('lambda',)
WHITESPACE = ' \t\r\n\f\v'
DIGIT_START = '0123456789.'
SIGNS = '+-'
INCOMPLETE = "Incomplete expression"


def _token_error(message, pos):
    """Create a SyntaxError that remembers the position in the source."""
    err = SyntaxError(message)
    err.pos = pos
    return err


def _parse_numeral(text, pos):
    try:
        return int(text)
    except ValueError:
        pass
    try:
        return float(text)
    except ValueError:
        raise _token_error(f"'{text}' is not a numeral", pos)


def _is_exponent_sign(s, j, start):
    """Return True if s[j] is a sign directly following a decimal exponent marker."""
    if j == 0 or s[j - 1] not in 'eE':
        return False
    mantissa = s[start:j - 1].lstrip(SIGNS)
    return mantissa.replace('.', '').isdigit()


def tokenize(s):
    """Split the source string into tokens.

    Numerals (optionally signed) become Python int/float objects;
    every other token is a str.
    """
    tokens = []
    i = 0
    n = len(s)
    while i < n:
        c = s[i]
        if c in WHITESPACE:
            i += 1
        elif c in DELIMITERS:
            tokens.append(c)
            i += 1
        elif c in DIGIT_START or (
                c in SIGNS and i + 1 < n and s[i + 1] in DIGIT_START):
            start = i
            j = i + 1 if c in SIGNS else i
            while j < n:
                ch = s[j]
                if ch.isalnum() or ch in '._':
                    j += 1
                elif ch in SIGNS and _is_exponent_sign(s, j, start):
                    j += 1
                else:
                    break
            tokens.append(_parse_numeral(s[start:j], start))
            i = j
        elif c.isalpha() or c == '_':
            j = i
            while j < n and (s[j].isalnum() or s[j] == '_'):
                j += 1
            tokens.append(s[i:j])
            i = j
        else:
            raise _token_error(f"'{c}' is not a token", i)
    return tokens


def next_token(src):
    """Return the next token of the buffer and advance; None when exhausted."""
    return src.pop()


def _incomplete():
    return SyntaxError(INCOMPLETE)


def _is_name(tok):
    return isinstance(tok, str) and tok not in DELIMITERS and tok not in KEYWORDS


def _expect(src, delimiter):
    tok = next_token(src)
    if tok is None:
        raise _incomplete()
    if tok != delimiter:
        raise SyntaxError(f"Expected '{delimiter}' but got '{tok}'")


def _parse_operands(src):
    """Parse call operands; the opening '(' has already been consumed."""
    operands = []
    if src.current() == ')':
        src.pop()
        return operands
    while True:
        operands.append(_parse_expr(src))
        tok = next_token(src)
        if tok is None:
            raise _incomplete()
        if tok == ')':
            return operands
        if tok != ',':
            raise SyntaxError(f"Expected ',' or ')' but got '{tok}'")


def _parse_lambda(src):
    """Parse 'lambda [params]: body'; the 'lambda' keyword has been consumed."""
    params = []
    if src.current() == ':':
        src.pop()
    else:
        while True:
            tok = next_token(src)
            if tok is None:
                raise _incomplete()
            if not _is_name(tok):
                raise SyntaxError(f"'{tok}' is not a parameter name")
            if tok in params:
                raise SyntaxError(f"Duplicate parameter '{tok}'")
            params.append(tok)
            tok = next_token(src)
            if tok is None:
                raise _incomplete()
            if tok == ':':
                break
            if tok != ',':
                raise SyntaxError(f"Expected ',' or ':' but got '{tok}'")
    body = _parse_expr(src)
    return LambdaExpr(params, body)


def _parse_primary(src):
    tok = next_token(src)
    if tok is None:
        raise _incomplete()
    if not isinstance(tok, str):
        return Literal(tok)
    if tok == '(':
        expr = _parse_expr(src)
        _expect(src, ')')
        return expr
    if tok == 'lambda':
        return _parse_lambda(src)
    if _is_name(tok):
        return Name(tok)
    raise SyntaxError(f"'{tok}' is not an expression")


def _parse_expr(src):
    expr = _parse_primary(src)
    while src.current() == '(':
        src.pop()
        operands = _parse_operands(src)
        expr = CallExpr(expr, operands)
    return expr


def read(s):
    """Tokenize the string and parse exactly one expression from it."""
    src = Buffer(tokenize(s))
    if src.current() is None:
        raise _incomplete()
    expr = _parse_expr(src)
    leftover = src.current()
    if leftover is not None:
        raise SyntaxError(f"Unexpected '{leftover}' after the expression")
    return expr
