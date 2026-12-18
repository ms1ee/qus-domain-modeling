"""Lexical analysis and parsing for PyCombinator."""

from src.buffer import Buffer
from src.expr import Literal, Name, CallExpr, LambdaExpr


DELIMITERS = ('(', ')', ',', ':')
KEYWORDS = ('lambda',)


def _syntax_error(message, position=None):
    """Create a SyntaxError, optionally recording the 0-based position."""
    error = SyntaxError(message)
    if position is not None:
        error.offset = position + 1
    return error


def _parse_numeral(text, position):
    try:
        return int(text)
    except ValueError:
        pass
    try:
        return float(text)
    except ValueError:
        raise _syntax_error(f"'{text}' is not a numeral", position) from None


def tokenize(s):
    """Convert a string into a list of tokens.

    Numeral tokens are Python numbers; every other token is a str.
    """
    tokens = []
    i = 0
    n = len(s)
    while i < n:
        c = s[i]
        if c.isspace():
            i += 1
            continue
        if c in DELIMITERS:
            tokens.append(c)
            i += 1
            continue
        if c.isalpha() or c == '_':
            j = i
            while j < n and (s[j].isalnum() or s[j] == '_'):
                j += 1
            tokens.append(s[i:j])
            i = j
            continue
        if c.isdigit() or (c in '-.' and i + 1 < n and s[i + 1].isdigit()):
            j = i + 1
            while j < n and (s[j].isalnum() or s[j] == '.'):
                j += 1
            tokens.append(_parse_numeral(s[i:j], i))
            i = j
            continue
        raise _syntax_error(f"'{c}' is not a token", i)
    return tokens


def next_token(src: Buffer):
    """Consume and return the next token from the buffer."""
    if src.current() is None:
        raise _syntax_error("Incomplete expression")
    return src.pop()


def _is_numeral(token):
    return isinstance(token, (int, float))


def _is_identifier(token):
    return (isinstance(token, str)
            and token not in DELIMITERS
            and token not in KEYWORDS)


def _expect(src, expected):
    token = next_token(src)
    if token != expected:
        raise SyntaxError(f"Expected '{expected}' but got '{token}'")


def _parse_lambda(src):
    parameters = []
    if src.current() != ':':
        while True:
            token = next_token(src)
            if not _is_identifier(token):
                raise SyntaxError(f"'{token}' is not a parameter name")
            if token in parameters:
                raise SyntaxError(f"Duplicate parameter '{token}'")
            parameters.append(token)
            if src.current() == ',':
                src.pop()
                continue
            break
    _expect(src, ':')
    body = _parse_expr(src)
    return LambdaExpr(parameters, body)


def _parse_args(src):
    """Parse call arguments; the opening '(' has already been consumed."""
    args = []
    if src.current() == ')':
        src.pop()
        return args
    while True:
        args.append(_parse_expr(src))
        if src.current() == ',':
            src.pop()
            continue
        _expect(src, ')')
        break
    return args


def _parse_expr(src):
    token = next_token(src)
    if _is_numeral(token):
        expr = Literal(token)
    elif token == 'lambda':
        expr = _parse_lambda(src)
    elif token == '(':
        expr = _parse_expr(src)
        _expect(src, ')')
    elif _is_identifier(token):
        expr = Name(token)
    else:
        raise SyntaxError(f"'{token}' is not an expression")
    while src.current() == '(':
        src.pop()
        args = _parse_args(src)
        expr = CallExpr(expr, args)
    return expr


def read(s: str):
    """Tokenize the string and parse exactly one expression from it."""
    src = Buffer(tokenize(s))
    expr = _parse_expr(src)
    if src.current() is not None:
        raise SyntaxError(f"Unexpected token '{src.current()}' after expression")
    return expr
