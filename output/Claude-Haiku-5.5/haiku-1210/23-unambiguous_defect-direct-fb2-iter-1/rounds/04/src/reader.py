"""Lexical analysis (tokenize) and syntactic analysis (parse) for PyCombinator."""

from src.buffer import Buffer
from src.expr import Literal, Name, CallExpr, LambdaExpr

DELIMITERS = ('(', ')', ',', ':')
OPERATORS = ('**', '//', '+', '-', '*', '/', '%')
OPERATOR_CHARS = '+-*/%'
BINARY_PRECEDENCE = {'+': 1, '-': 1, '*': 2, '/': 2, '//': 2, '%': 2, '**': 4}
WHITESPACE = ' \t\r\n\f\v'
DIGITS = '0123456789'
KEYWORDS = ('lambda',)
INCOMPLETE_MESSAGE = "Incomplete expression"


def _is_ascii_letter(c):
    return ('a' <= c <= 'z') or ('A' <= c <= 'Z')


def _is_name_start(c):
    return _is_ascii_letter(c) or c == '_'


def _is_name_char(c):
    return _is_name_start(c) or c in DIGITS


def _starts_numeral(src, offset=0):
    """Return True if a numeral begins at the given lookahead offset."""
    c = src.peek(offset)
    if c is None:
        return False
    if c in DIGITS:
        return True
    if c == '.':
        nxt = src.peek(offset + 1)
        return nxt is not None and nxt in DIGITS
    return False


def _read_numeral(src):
    """Read a numeral starting at the cursor and return it as a Python number."""
    text = ""
    while True:
        c = src.current()
        if c is None:
            break
        if c in DIGITS or c == '.' or _is_ascii_letter(c):
            pass
        elif c in ('+', '-') and text[-1:] in ('e', 'E') and text[:1] in (DIGITS + '.'):
            pass
        else:
            break
        text += c
        src.pop()
    try:
        if text.isdigit():
            return int(text)
        return float(text)
    except ValueError:
        raise SyntaxError(f"'{text}' is not a numeral")


def _read_name(src):
    """Read an identifier or keyword starting at the cursor."""
    text = ""
    while True:
        c = src.current()
        if c is None or not _is_name_char(c):
            break
        text += c
        src.pop()
    return text


def next_token(src: Buffer):
    """Read one token from the buffer.

    Returns a token, or None if the consumed characters were whitespace.
    Numerals are returned as Python numbers; every other token is a str.
    """
    c = src.current()
    if c is None:
        return None
    if c in WHITESPACE:
        src.pop()
        return None
    if c in DELIMITERS:
        src.pop()
        return c
    if c in OPERATOR_CHARS:
        two = c + (src.peek(1) or '')
        if two in ('**', '//'):
            src.pop()
            src.pop()
            return two
        src.pop()
        return c
    if _starts_numeral(src, 0):
        return _read_numeral(src)
    if _is_name_start(c):
        return _read_name(src)
    raise SyntaxError(f"'{c}' is not a token")


def tokenize(s: str) -> list:
    """Convert a string into a list of tokens."""
    src = Buffer(s)
    tokens = []
    while src.has_more():
        c = src.current()
        if c in ('+', '-') and _starts_numeral(src, 1) and (
            not tokens or tokens[-1] in ('(', ',', ':')
        ):
            src.pop()
            number = _read_numeral(src)
            tokens.append(-number if c == '-' else number)
            continue
        token = next_token(src)
        if token is not None:
            tokens.append(token)
    return tokens


def _is_numeral(token):
    return isinstance(token, (int, float)) and not isinstance(token, bool)


def _is_name(token):
    return isinstance(token, str) and token not in DELIMITERS and token not in KEYWORDS


def _is_binary_op(token):
    return isinstance(token, str) and token in BINARY_PRECEDENCE


def _next(src):
    """Consume the next token; raise if the input has ended."""
    if not src.has_more():
        raise SyntaxError(INCOMPLETE_MESSAGE)
    return src.pop()


def _read_params(src):
    """Read a lambda parameter list up to and including the ':' delimiter."""
    params = []
    tok = _next(src)
    if tok == ':':
        return params
    while True:
        if not _is_name(tok):
            raise SyntaxError(f"Unexpected token '{tok}'")
        params.append(tok)
        tok = _next(src)
        if tok == ':':
            return params
        if tok != ',':
            raise SyntaxError(f"Unexpected token '{tok}'")
        tok = _next(src)


def _read_operands(src):
    """Read call operands up to and including the closing ')'."""
    operands = []
    if src.current() == ')':
        src.pop()
        return operands
    while True:
        operands.append(_read_expr(src))
        tok = _next(src)
        if tok == ')':
            return operands
        if tok != ',':
            raise SyntaxError(f"Unexpected token '{tok}'")


def _read_primary(src):
    """Read a literal, name, lambda expression or parenthesized expression."""
    tok = _next(src)
    if _is_numeral(tok):
        return Literal(tok)
    if tok == 'lambda':
        params = _read_params(src)
        body = _read_expr(src)
        return LambdaExpr(params, body)
    if tok == '(':
        expr = _read_expr(src)
        closing = _next(src)
        if closing != ')':
            raise SyntaxError(f"Unexpected token '{closing}'")
        return expr
    if _is_name(tok) or (isinstance(tok, str) and tok in OPERATORS):
        return Name(tok)
    raise SyntaxError(f"Unexpected token '{tok}'")


def _read_postfix(src):
    """Read a primary expression followed by any call applications."""
    expr = _read_primary(src)
    while src.current() == '(':
        src.pop()
        operands = _read_operands(src)
        expr = CallExpr(expr, operands)
    return expr


def _read_unary(src):
    """Read an optional unary plus/minus, then a postfix expression."""
    tok = src.current()
    if isinstance(tok, str) and tok in ('+', '-') and src.peek(1) != '(':
        src.pop()
        operand = _read_unary(src)
        return CallExpr(Name(tok), [operand])
    return _read_postfix(src)


def _read_binary(src, min_precedence):
    """Read an expression using precedence climbing for infix operators."""
    left = _read_unary(src)
    while _is_binary_op(src.current()) and BINARY_PRECEDENCE[src.current()] >= min_precedence:
        op = src.pop()
        precedence = BINARY_PRECEDENCE[op]
        next_min = precedence if op == '**' else precedence + 1
        right = _read_binary(src, next_min)
        left = CallExpr(Name(op), [left, right])
    return left


def _read_expr(src):
    """Read a full expression."""
    return _read_binary(src, 1)


def read(s: str):
    """Tokenize the string and parse exactly one expression from it."""
    src = Buffer(tokenize(s))
    if not src.has_more():
        raise SyntaxError(INCOMPLETE_MESSAGE)
    expr = _read_expr(src)
    if src.has_more():
        raise SyntaxError(f"Unexpected token '{src.current()}'")
    return expr
