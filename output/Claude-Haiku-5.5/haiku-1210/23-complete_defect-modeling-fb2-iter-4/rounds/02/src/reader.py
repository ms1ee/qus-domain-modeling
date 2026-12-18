"""Lexical and syntactic analysis for PyCombinator.

tokenize() turns source text into a list of tokens. Numerals become Python
numbers; every other token is a string. read() tokenizes the text and parses
exactly one expression from it.
"""

from src.buffer import Buffer
from src.expr import Literal, Name, CallExpr, LambdaExpr

_DELIMITERS = ('(', ')', ',', ':')
_KEYWORD = 'lambda'


def _parse_numeral(text: str):
    """Convert numeral text to int or float, or raise SyntaxError."""
    valid_chars = all(ch in '0123456789.' for ch in text)
    has_digit = any('0' <= ch <= '9' for ch in text)
    if valid_chars and has_digit and text.count('.') <= 1:
        if '.' in text:
            return float(text)
        return int(text)
    raise SyntaxError(f"'{text}' is not a numeral")


def next_token(src: Buffer):
    """Read the next token from the buffer.

    Returns an int/float for numerals, a str for other tokens, or None when
    the buffer is exhausted. Whitespace is skipped.
    """
    while src.has_more() and src.current().isspace():
        src.pop()
    if not src.has_more():
        return None

    char = src.current()

    # Numeral: starts with a digit, or with '.' followed by a digit.
    if ('0' <= char <= '9') or (char == '.' and src.peek() is not None
                                 and '0' <= src.peek() <= '9'):
        start = src.position
        while src.has_more() and (src.current().isalnum()
                                  or src.current() in '._'):
            src.pop()
        text = src.source[start:src.position]
        return _parse_numeral(text)

    if char in _DELIMITERS:
        src.pop()
        return char

    if char.isalpha() or char == '_':
        start = src.position
        while src.has_more() and (src.current().isalnum() or src.current() == '_'):
            src.pop()
        word = src.source[start:src.position]
        return word

    raise SyntaxError(f"'{char}' is not a token")


def tokenize(s: str) -> list:
    """Convert a source string into a list of tokens."""
    src = Buffer(s)
    tokens = []
    while True:
        token = next_token(src)
        if token is None:
            break
        tokens.append(token)
    return tokens


def _is_number(tok) -> bool:
    return isinstance(tok, (int, float)) and not isinstance(tok, bool)


def _is_name(tok) -> bool:
    if not isinstance(tok, str) or not tok:
        return False
    if tok == _KEYWORD or tok in _DELIMITERS:
        return False
    return tok[0].isalpha() or tok[0] == '_'


def _expect(tokens, i, delimiter):
    """Consume the given delimiter at index i and return the next index."""
    if i >= len(tokens):
        raise SyntaxError("Incomplete expression")
    if tokens[i] != delimiter:
        raise SyntaxError(f"Unexpected token '{tokens[i]}'")
    return i + 1


def _parse_operands(tokens, i):
    """Parse call operands after an opening '(' (index i points past it)."""
    n = len(tokens)
    operands = []
    if i < n and tokens[i] == ')':
        return operands, i + 1
    while True:
        operand, i = _parse_expr(tokens, i)
        operands.append(operand)
        if i >= n:
            raise SyntaxError("Incomplete expression")
        if tokens[i] == ',':
            i += 1
            continue
        if tokens[i] == ')':
            return operands, i + 1
        raise SyntaxError(f"Unexpected token '{tokens[i]}'")


def _parse_lambda(tokens, i):
    """Parse 'lambda [params]: body' starting at the 'lambda' keyword."""
    n = len(tokens)
    i += 1  # skip 'lambda'
    parameters = []
    if i < n and _is_name(tokens[i]):
        parameters.append(tokens[i])
        i += 1
        while i < n and tokens[i] == ',':
            i += 1
            if i >= n:
                raise SyntaxError("Incomplete expression")
            if not _is_name(tokens[i]):
                raise SyntaxError(f"Unexpected token '{tokens[i]}'")
            parameters.append(tokens[i])
            i += 1
    i = _expect(tokens, i, ':')
    body, i = _parse_expr(tokens, i)
    return LambdaExpr(parameters, body), i


def _parse_expr(tokens, i):
    """Parse one expression starting at index i.

    Returns a tuple (expr, next_index).
    """
    n = len(tokens)
    if i >= n:
        raise SyntaxError("Incomplete expression")

    tok = tokens[i]
    if _is_number(tok):
        expr = Literal(tok)
        i += 1
    elif tok == _KEYWORD:
        expr, i = _parse_lambda(tokens, i)
    elif tok == '(':
        expr, i = _parse_expr(tokens, i + 1)
        i = _expect(tokens, i, ')')
    elif _is_name(tok):
        expr = Name(tok)
        i += 1
    else:
        raise SyntaxError(f"Unexpected token '{tok}'")

    # Postfix call expressions: f(...)(...)...
    while i < n and tokens[i] == '(':
        operands, i = _parse_operands(tokens, i + 1)
        expr = CallExpr(expr, operands)

    return expr, i


def read(s: str):
    """Tokenize the string and parse exactly one expression from it."""
    tokens = tokenize(s)
    if not tokens:
        raise SyntaxError("Incomplete expression")
    expr, i = _parse_expr(tokens, 0)
    if i < len(tokens):
        raise SyntaxError(f"Unexpected token '{tokens[i]}'")
    return expr
