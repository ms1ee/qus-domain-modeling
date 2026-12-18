"""Lexical analysis (tokenize) and syntax analysis (read) for PyCombinator."""

from src.buffer import Buffer
from src.expr import Literal, Name, CallExpr, LambdaExpr

DELIMITERS = ('(', ')', ',', ':')
KEYWORDS = ('lambda',)
OPERATOR_CHARS = '+-*/%'


def _syntax_error(message, source, index):
    """Build a SyntaxError that remembers its location in the source text."""
    err = SyntaxError(message)
    err.offset = index + 1
    err.text = source
    return err


def _is_ident_start(c):
    return c == '_' or c.isalpha()


def _is_ident_part(c):
    return c == '_' or c.isalnum()


def _is_digit(c):
    return '0' <= c <= '9'


def _scan_numeral(s, start):
    """Return the end index of the numeral text starting at `start`."""
    n = len(s)
    j = start
    while j < n:
        c = s[j]
        if c.isalnum() or c in '._':
            j += 1
        elif c in '+-' and j > start and s[j - 1] in 'eE':
            # Exponent sign, e.g. 1e+5
            j += 1
        else:
            break
    return j


def _to_numeral(text, source, index):
    """Convert numeral text to a Python int or float, or raise SyntaxError."""
    try:
        return int(text)
    except ValueError:
        pass
    try:
        return float(text)
    except ValueError:
        raise _syntax_error(f"'{text}' is not a numeral", source, index)


def _signed_numeral_follows(s, i):
    """True if a sign at index i is immediately followed by a numeral."""
    n = len(s)
    if i + 1 >= n:
        return False
    nxt = s[i + 1]
    if _is_digit(nxt):
        return True
    return nxt == '.' and i + 2 < n and _is_digit(s[i + 2])


def tokenize(s: str) -> list:
    """Split source text into tokens.

    Numeral tokens (including signed numerals such as -3 or +2.5) are returned
    as Python numbers; every other token (delimiters, the keyword 'lambda',
    identifiers, operator symbols) is returned as a str.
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
        if c in '+-' and _signed_numeral_follows(s, i):
            j = _scan_numeral(s, i + 1)
            tokens.append(_to_numeral(s[i:j], s, i))
            i = j
            continue
        if c in OPERATOR_CHARS:
            if s[i:i + 2] == '**':
                tokens.append('**')
                i += 2
            else:
                tokens.append(c)
                i += 1
            continue
        if _is_ident_start(c):
            j = i + 1
            while j < n and _is_ident_part(s[j]):
                j += 1
            tokens.append(s[i:j])
            i = j
            continue
        if _is_digit(c) or (c == '.' and i + 1 < n and _is_digit(s[i + 1])):
            j = _scan_numeral(s, i)
            tokens.append(_to_numeral(s[i:j], s, i))
            i = j
            continue
        raise _syntax_error(f"'{c}' is not a token", s, i)
    return tokens


def next_token(src: Buffer):
    """Consume and return the next token of the buffer.

    Raises SyntaxError("Incomplete expression") if no tokens remain.
    """
    if not src.has_more():
        raise SyntaxError("Incomplete expression")
    return src.pop()


def _is_number(token) -> bool:
    return isinstance(token, (int, float)) and not isinstance(token, bool)


def _is_name(token) -> bool:
    return isinstance(token, str) and token not in DELIMITERS and token not in KEYWORDS


def _expect(src: Buffer, expected: str):
    token = next_token(src)
    if token != expected:
        raise SyntaxError(f"Unexpected token '{token}'")


def _parse_operands(src: Buffer) -> list:
    """Parse call arguments after the opening parenthesis, through the closing one."""
    operands = []
    if src.current() == ')':
        src.pop()
        return operands
    while True:
        operands.append(_parse_expr(src))
        token = next_token(src)
        if token == ')':
            return operands
        if token != ',':
            raise SyntaxError(f"Unexpected token '{token}'")


def _parse_lambda(src: Buffer) -> LambdaExpr:
    """Parse a lambda expression after the 'lambda' keyword."""
    params = []
    token = next_token(src)
    if token == ':':
        return LambdaExpr(params, _parse_expr(src))
    while True:
        if not _is_name(token):
            raise SyntaxError(f"Unexpected token '{token}'")
        if token in params:
            raise SyntaxError(f"Duplicate parameter '{token}'")
        params.append(token)
        token = next_token(src)
        if token == ':':
            break
        if token != ',':
            raise SyntaxError(f"Unexpected token '{token}'")
        token = next_token(src)
    return LambdaExpr(params, _parse_expr(src))


def _parse_expr(src: Buffer):
    """Parse one expression (primary followed by any number of call suffixes)."""
    token = next_token(src)
    if _is_number(token):
        expr = Literal(token)
    elif token == 'lambda':
        expr = _parse_lambda(src)
    elif token == '(':
        expr = _parse_expr(src)
        _expect(src, ')')
    elif _is_name(token):
        expr = Name(token)
    else:
        raise SyntaxError(f"Unexpected token '{token}'")

    while src.has_more() and src.current() == '(':
        src.pop()
        expr = CallExpr(expr, _parse_operands(src))
    return expr


def read(s: str):
    """Tokenize the source string and parse exactly one expression from it."""
    src = Buffer(tokenize(s))
    if not src.has_more():
        raise SyntaxError("Incomplete expression")
    expr = _parse_expr(src)
    if src.has_more():
        raise SyntaxError(f"Unexpected token '{src.current()}'")
    return expr
