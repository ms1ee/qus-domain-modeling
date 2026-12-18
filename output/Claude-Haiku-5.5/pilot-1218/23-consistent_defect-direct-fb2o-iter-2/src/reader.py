"""Lexical analysis (tokenize) and syntactic analysis (parsing)."""

from src.buffer import Buffer
from src.expr import CallExpr, Literal, Name, LambdaExpr

DELIMITERS = ('(', ')', ',', ':')
KEYWORD_LAMBDA = 'lambda'


def _is_ascii_digit(c):
    return '0' <= c <= '9'


def _is_ascii_letter(c):
    return ('a' <= c <= 'z') or ('A' <= c <= 'Z')


def _is_name_start(c):
    return _is_ascii_letter(c) or c == '_'


def _is_name_char(c):
    return _is_name_start(c) or _is_ascii_digit(c)


def _is_numeral_char(c):
    return _is_ascii_letter(c) or _is_ascii_digit(c) or c == '.'


def _is_numeral_start(s, i):
    c = s[i]
    nxt = s[i + 1] if i + 1 < len(s) else ''
    if _is_ascii_digit(c):
        return True
    if c == '-':
        return nxt != '' and (_is_ascii_digit(nxt) or nxt == '.')
    if c == '.':
        return nxt != '' and _is_ascii_digit(nxt)
    return False


def _parse_numeral(text):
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

    Numeral tokens are returned as Python numbers; every other token is a str.
    """
    tokens = []
    i, n = 0, len(s)
    while i < n:
        c = s[i]
        if c.isspace():
            i += 1
            continue
        if c in DELIMITERS:
            tokens.append(c)
            i += 1
            continue
        if _is_numeral_start(s, i):
            j = i + 1
            while j < n and _is_numeral_char(s[j]):
                j += 1
            tokens.append(_parse_numeral(s[i:j]))
            i = j
            continue
        if _is_name_start(c):
            j = i + 1
            while j < n and _is_name_char(s[j]):
                j += 1
            tokens.append(s[i:j])
            i = j
            continue
        raise SyntaxError(f"'{c}' is not a token")
    return tokens


def next_token(src: Buffer):
    """Consume and return the next token of the buffer."""
    if not src.has_more():
        raise SyntaxError("Incomplete expression")
    return src.pop()


def _is_numeral(token):
    return isinstance(token, (int, float)) and not isinstance(token, bool)


def _is_identifier(token):
    return (
        isinstance(token, str)
        and token not in DELIMITERS
        and token != KEYWORD_LAMBDA
    )


def _read_operands(src):
    """Read call operands up to and including the closing parenthesis."""
    operands = []
    if src.current() == ')':
        src.pop()
        return operands
    while True:
        operands.append(_read_expr(src))
        token = src.current()
        if token is None:
            raise SyntaxError("Incomplete expression")
        if token == ',':
            src.pop()
            continue
        if token == ')':
            src.pop()
            return operands
        raise SyntaxError(f"Unexpected token '{token}'")


def _read_lambda(src):
    """Read the parameters, colon and body after the 'lambda' keyword."""
    parameters = []
    if src.current() != ':':
        while True:
            token = src.current()
            if token is None:
                raise SyntaxError("Incomplete expression")
            if not _is_identifier(token):
                raise SyntaxError(f"Unexpected token '{token}'")
            if token in parameters:
                raise SyntaxError(f"Duplicate parameter '{token}'")
            src.pop()
            parameters.append(token)
            token = src.current()
            if token == ',':
                src.pop()
                continue
            break
    token = src.current()
    if token is None:
        raise SyntaxError("Incomplete expression")
    if token != ':':
        raise SyntaxError(f"Unexpected token '{token}'")
    src.pop()
    body = _read_expr(src)
    return LambdaExpr(parameters, body)


def _read_primary(src):
    token = src.current()
    if token is None:
        raise SyntaxError("Incomplete expression")
    if _is_numeral(token):
        src.pop()
        return Literal(token)
    if token == '(':
        src.pop()
        expr = _read_expr(src)
        closing = src.current()
        if closing is None:
            raise SyntaxError("Incomplete expression")
        if closing != ')':
            raise SyntaxError(f"Unexpected token '{closing}'")
        src.pop()
        return expr
    if token == KEYWORD_LAMBDA:
        src.pop()
        return _read_lambda(src)
    if token in DELIMITERS:
        raise SyntaxError(f"Unexpected token '{token}'")
    src.pop()
    return Name(token)


def _read_expr(src):
    expr = _read_primary(src)
    while src.current() == '(':
        src.pop()
        operands = _read_operands(src)
        expr = CallExpr(expr, operands)
    return expr


def read(s: str):
    """Tokenize the string and parse exactly one expression from it."""
    src = Buffer(tokenize(s))
    expr = _read_expr(src)
    if src.has_more():
        raise SyntaxError(f"Unexpected token '{src.current()}'")
    return expr
