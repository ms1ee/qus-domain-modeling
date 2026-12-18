"""Lexical analysis and syntax analysis for PyCombinator."""

from src.buffer import Buffer
from src.expr import Literal, Name, CallExpr, LambdaExpr

DELIMITERS = ('(', ')', ',', ':')
KEYWORDS = ('lambda',)
OPERATOR_CHARS = ('+', '-', '*', '/', '%')

# Binary (infix) operators and their precedence; higher binds tighter.
BINARY_PRECEDENCE = {
    '+': 1,
    '-': 1,
    '*': 2,
    '/': 2,
    '//': 2,
    '%': 2,
    '**': 3,
}


def _is_digit(c):
    return '0' <= c <= '9'


def _is_letter(c):
    return ('a' <= c <= 'z') or ('A' <= c <= 'Z')


def _is_identifier_start(c):
    return _is_letter(c) or c == '_'


def _is_identifier_part(c):
    return _is_identifier_start(c) or _is_digit(c)


def _read_numeral(src, prefix):
    """Read a numeral; `prefix` is an already consumed sign or empty string."""
    chars = [prefix] if prefix else []
    while src.has_more():
        c = src.current()
        if _is_identifier_part(c) or c == '.':
            chars.append(src.pop())
        elif c in ('+', '-') and chars and chars[-1] in ('e', 'E'):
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
        raise SyntaxError(f"'{text}' is not a numeral") from None


def _read_identifier(src):
    """Read an identifier starting at the current position of the character buffer."""
    chars = []
    while src.has_more() and _is_identifier_part(src.current()):
        chars.append(src.pop())
    return ''.join(chars)


def next_token(src):
    """Read the next token from a character Buffer.

    Whitespace is skipped. Returns the token (a Python number for numerals,
    a str for everything else), or None if the buffer is exhausted.
    Raises SyntaxError for characters that cannot start a token or for
    malformed numerals.
    """
    while src.has_more() and src.current().isspace():
        src.pop()
    if not src.has_more():
        return None
    c = src.current()
    if c in DELIMITERS:
        return src.pop()
    if _is_digit(c) or c == '.':
        return _read_numeral(src, '')
    if c in ('+', '-'):
        nxt = src.peek(1)
        if nxt is not None and (_is_digit(nxt) or nxt == '.'):
            return _read_numeral(src, src.pop())
        return src.pop()
    if c == '*' and src.peek(1) == '*':
        src.pop()
        src.pop()
        return '**'
    if c == '/' and src.peek(1) == '/':
        src.pop()
        src.pop()
        return '//'
    if c in OPERATOR_CHARS:
        return src.pop()
    if _is_identifier_start(c):
        return _read_identifier(src)
    raise SyntaxError(f"'{c}' is not a token")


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


def _is_number_token(tok):
    return isinstance(tok, (int, float)) and not isinstance(tok, bool)


def _is_identifier_token(tok):
    return isinstance(tok, str) and tok not in DELIMITERS and tok not in KEYWORDS


def _is_operator_token(tok):
    return isinstance(tok, str) and tok in OPERATOR_CHARS + ('**', '//')


def _take(src):
    """Consume the next token of the token buffer; fail if input ended."""
    if not src.has_more():
        raise SyntaxError("Incomplete expression")
    return src.pop()


def _expect(src, expected):
    tok = _take(src)
    if tok != expected:
        raise SyntaxError(f"Unexpected '{tok}', expected '{expected}'")


def _read_params(src):
    """Read a lambda parameter list up to (not including) the ':' token."""
    params = []
    if src.has_more() and src.current() == ':':
        return params
    while True:
        tok = _take(src)
        if not _is_identifier_token(tok):
            raise SyntaxError(f"Unexpected '{tok}' in parameter list")
        if tok in params:
            raise SyntaxError(f"Duplicate parameter '{tok}'")
        params.append(tok)
        if src.has_more() and src.current() == ',':
            src.pop()
            continue
        break
    return params


def _read_operands(src):
    """Read call operands after the opening '(' has been consumed."""
    operands = []
    if src.has_more() and src.current() == ')':
        src.pop()
        return operands
    while True:
        operands.append(_read_expr(src))
        tok = _take(src)
        if tok == ')':
            return operands
        if tok == ',':
            continue
        raise SyntaxError(f"Unexpected '{tok}', expected ',' or ')'")


def _read_primary(src):
    tok = _take(src)
    if _is_number_token(tok):
        return Literal(tok)
    if tok == '(':
        expr = _read_expr(src)
        _expect(src, ')')
        return expr
    if tok == 'lambda':
        params = _read_params(src)
        _expect(src, ':')
        body = _read_expr(src)
        return LambdaExpr(params, body)
    if _is_identifier_token(tok) or _is_operator_token(tok):
        return Name(tok)
    raise SyntaxError(f"Unexpected '{tok}'")


def _read_postfix(src):
    """Parse a primary expression followed by any number of call suffixes."""
    expr = _read_primary(src)
    while src.has_more() and src.current() == '(':
        src.pop()
        operands = _read_operands(src)
        expr = CallExpr(expr, operands)
    return expr


def _read_binary(src, min_prec):
    """Precedence-climbing parser for infix arithmetic operators."""
    left = _read_postfix(src)
    while src.has_more():
        op = src.current()
        if not isinstance(op, str) or op not in BINARY_PRECEDENCE:
            break
        prec = BINARY_PRECEDENCE[op]
        if prec < min_prec:
            break
        src.pop()
        next_min = prec if op == '**' else prec + 1  # '**' is right-associative
        right = _read_binary(src, next_min)
        left = CallExpr(Name(op), [left, right])
    return left


def _read_expr(src):
    """Parse one expression (infix arithmetic, calls, lambdas, literals, names)."""
    return _read_binary(src, 0)


def read(s):
    """Tokenize the string and parse exactly one expression from it."""
    tokens = tokenize(s)
    src = Buffer(tokens)
    expr = _read_expr(src)
    if src.has_more():
        raise SyntaxError(f"Unexpected '{src.current()}' after complete expression")
    return expr
