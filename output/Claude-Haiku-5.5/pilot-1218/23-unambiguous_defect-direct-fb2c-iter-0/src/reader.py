"""Lexical analysis (tokenize) and syntax analysis (parse) for PyCombinator."""

from src.buffer import Buffer
from src.expr import Literal, Name, CallExpr, LambdaExpr

DELIMITERS = ('(', ')', ',', ':')
KEYWORDS = ('lambda',)
# Operator names, longest first so that greedy matching works.
OPERATORS = ('**', '//', '+', '-', '*', '/', '%')


def _is_digit(c):
    return '0' <= c <= '9'


def _is_identifier_start(c):
    return c.isalpha() or c == '_'


def _is_identifier_part(c):
    return c.isalnum() or c == '_'


def _numeral_end(s, start):
    """Return the index just past the numeral text beginning at start."""
    j = start
    n = len(s)
    while j < n:
        c = s[j]
        if c in '+-' and j > start and s[j - 1] in 'eE':
            j += 1
        elif c.isalnum() or c in '._':
            j += 1
        else:
            break
    return j


def _parse_numeral(text):
    """Convert numeral text to an int or float, or raise SyntaxError."""
    try:
        return int(text)
    except ValueError:
        pass
    try:
        return float(text)
    except ValueError:
        raise SyntaxError(f"'{text}' is not a numeral") from None


def _match_operator(s, i):
    for op in OPERATORS:
        if s.startswith(op, i):
            return op
    return None


def _expects_operand(tokens):
    """True if the next token should start an operand."""
    if not tokens:
        return True
    last = tokens[-1]
    return isinstance(last, str) and (
        last in ('(', ',', ':', 'lambda') or last in OPERATORS
    )


def tokenize(s):
    """Split a string into tokens.

    Numeral tokens (including negative and decimal numbers) are returned as
    Python numbers; every other token is a str. Whitespace is skipped.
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
        elif c == '-' and i + 1 < n and (
                _is_digit(s[i + 1])
                or (s[i + 1] == '.' and i + 2 < n and _is_digit(s[i + 2]))):
            # A '-' directly before a digit always begins a negative numeral.
            j = _numeral_end(s, i + 1)
            tokens.append(_parse_numeral(s[i:j]))
            i = j
        elif (c == '+' and i + 1 < n
              and (_is_digit(s[i + 1])
                   or (s[i + 1] == '.' and i + 2 < n and _is_digit(s[i + 2])))
              and _expects_operand(tokens)):
            j = _numeral_end(s, i + 1)
            tokens.append(_parse_numeral(s[i:j]))
            i = j
        elif _is_digit(c) or (c == '.' and i + 1 < n and _is_digit(s[i + 1])):
            j = _numeral_end(s, i)
            tokens.append(_parse_numeral(s[i:j]))
            i = j
        elif _match_operator(s, i) is not None:
            op = _match_operator(s, i)
            tokens.append(op)
            i += len(op)
        elif _is_identifier_start(c):
            j = i + 1
            while j < n and _is_identifier_part(s[j]):
                j += 1
            tokens.append(s[i:j])
            i = j
        else:
            raise SyntaxError(f"'{c}' is not a token")
    return tokens


def next_token(src: Buffer):
    """Consume and return the next token from the buffer.

    Raises SyntaxError("Incomplete expression") when the buffer is exhausted.
    """
    if not src.has_more():
        raise SyntaxError("Incomplete expression")
    return src.pop()


def _is_number(tok):
    return isinstance(tok, (int, float)) and not isinstance(tok, bool)


def _is_identifier(tok):
    return (isinstance(tok, str) and tok != ''
            and tok not in DELIMITERS and tok not in KEYWORDS
            and _is_identifier_start(tok[0]))


def _is_name(tok):
    return isinstance(tok, str) and (tok in OPERATORS or _is_identifier(tok))


def _unexpected(tok):
    return SyntaxError(f"Unexpected token '{tok}'")


def _read_lambda(src):
    """Parse the parameter list and body after the 'lambda' keyword."""
    params = []
    tok = next_token(src)
    if tok != ':':
        while True:
            if not _is_identifier(tok):
                raise _unexpected(tok)
            if tok in params:
                raise SyntaxError(f"Duplicate parameter '{tok}'")
            params.append(tok)
            tok = next_token(src)
            if tok == ':':
                break
            if tok != ',':
                raise _unexpected(tok)
            tok = next_token(src)
    body = _read_expr(src)
    return LambdaExpr(params, body)


def _read_atom(src):
    """Parse a literal, name, parenthesized expression, or lambda expression."""
    tok = next_token(src)
    if tok == 'lambda':
        return _read_lambda(src)
    if tok == '(':
        expr = _read_expr(src)
        closing = next_token(src)
        if closing != ')':
            raise _unexpected(closing)
        return expr
    if _is_number(tok):
        return Literal(tok)
    if _is_name(tok):
        return Name(tok)
    raise _unexpected(tok)


def _read_operands(src):
    """Parse call arguments after an opening parenthesis has been consumed."""
    operands = []
    if src.has_more() and src.current() == ')':
        src.pop()
        return operands
    while True:
        operands.append(_read_expr(src))
        tok = next_token(src)
        if tok == ')':
            return operands
        if tok != ',':
            raise _unexpected(tok)


def _read_expr(src):
    """Parse an expression including any chained call suffixes."""
    expr = _read_atom(src)
    while src.has_more() and src.current() == '(':
        src.pop()
        operands = _read_operands(src)
        expr = CallExpr(expr, operands)
    return expr


def read(s: str):
    """Tokenize the string and parse exactly one expression."""
    src = Buffer(tokenize(s))
    if not src.has_more():
        raise SyntaxError("Incomplete expression")
    expr = _read_expr(src)
    if src.has_more():
        raise SyntaxError(f"Unexpected token '{src.current()}'")
    return expr
