"""Lexical analysis (tokenize) and syntax analysis (parsing) for PyCombinator."""

from src.buffer import Buffer
from src.expr import Literal, Name, CallExpr, LambdaExpr

DELIMITERS = ('(', ')', ',', ':')
KEYWORDS = ('lambda',)
DIGITS = '0123456789'


def _is_number(tok):
    return isinstance(tok, (int, float)) and not isinstance(tok, bool)


def _is_identifier(tok):
    return (isinstance(tok, str)
            and tok not in DELIMITERS
            and tok not in KEYWORDS
            and tok.isidentifier())


def _is_name_start(c):
    return c.isascii() and (c.isalpha() or c == '_')


def _is_name_char(c):
    return c.isascii() and (c.isalnum() or c == '_')


def _scan_numeral(s, i):
    """Scan a numeral starting at index i. Return (token, next_index).

    Digits, '.', underscores (digit separators), letters (so that malformed
    text such as '3x' is reported as a bad numeral) and exponent signs are
    part of the numeral.
    """
    n = len(s)
    j = i
    while j < n:
        c = s[j]
        if c in DIGITS or c == '.' or c == '_' or (c.isascii() and c.isalpha()):
            if c in 'eE' and j + 1 < n and s[j + 1] in '+-':
                j += 2
            else:
                j += 1
        else:
            break
    text = s[i:j]
    try:
        return int(text), j
    except ValueError:
        pass
    try:
        if text.lower().startswith(('inf', 'nan')) or not text[0] in DIGITS + '.':
            raise ValueError(text)
        return float(text), j
    except ValueError:
        raise SyntaxError(f"'{text}' is not a numeral") from None


def _starts_numeral(s, i):
    n = len(s)
    c = s[i]
    if c in DIGITS:
        return True
    return c == '.' and i + 1 < n and s[i + 1] in DIGITS


def tokenize(s):
    """Convert a string into a list of tokens.

    Numerals become Python numbers; every other token is a str.
    A leading sign directly attached to a numeral at the start of an
    expression (or after '(', ',', ':' or 'lambda') is part of the numeral.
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
        elif _starts_numeral(s, i):
            tok, i = _scan_numeral(s, i)
            tokens.append(tok)
        elif (c in '+-' and i + 1 < n and _starts_numeral(s, i + 1)
              and (not tokens or (isinstance(tokens[-1], str)
                                  and (tokens[-1] in DELIMITERS
                                       or tokens[-1] in KEYWORDS)))):
            tok, i = _scan_numeral(s, i + 1)
            tokens.append(-tok if c == '-' else tok)
        elif _is_name_start(c):
            j = i
            while j < n and _is_name_char(s[j]):
                j += 1
            tokens.append(s[i:j])
            i = j
        else:
            raise SyntaxError(f"'{c}' is not a token")
    return tokens


def _expect(src, expected):
    tok = src.pop()
    if tok != expected:
        raise SyntaxError(f"Expected '{expected}' but found '{tok}'")


def _parse_lambda(src):
    """Parse the part after the 'lambda' keyword."""
    params = []
    if src.current() != ':':
        while True:
            tok = src.pop()
            if not _is_identifier(tok):
                raise SyntaxError(f"Unexpected token '{tok}' in parameter list")
            if tok in params:
                raise SyntaxError(f"Duplicate parameter '{tok}'")
            params.append(tok)
            if src.current() == ',':
                src.pop()
                continue
            break
    _expect(src, ':')
    body = next_token(src)
    return LambdaExpr(params, body)


def _parse_operands(src):
    """Parse call operands; the opening '(' has already been consumed."""
    operands = []
    if src.current() == ')':
        src.pop()
        return operands
    while True:
        operands.append(next_token(src))
        tok = src.pop()
        if tok == ')':
            return operands
        if tok != ',':
            raise SyntaxError(f"Expected ',' or ')' but found '{tok}'")


def next_token(src):
    """Parse one expression from the buffer src and return its Expr tree."""
    tok = src.pop()
    if _is_number(tok):
        expr = Literal(tok)
    elif tok == 'lambda':
        expr = _parse_lambda(src)
    elif tok == '(':
        expr = next_token(src)
        _expect(src, ')')
    elif _is_identifier(tok):
        expr = Name(tok)
    else:
        raise SyntaxError(f"Unexpected token '{tok}'")

    while src.current() == '(':
        src.pop()
        operands = _parse_operands(src)
        expr = CallExpr(expr, operands)
    return expr


def read(s):
    """Tokenize the string s and parse exactly one expression from it."""
    src = Buffer(tokenize(s))
    expr = next_token(src)
    if src.has_more():
        raise SyntaxError(f"Unexpected token '{src.current()}' after expression")
    return expr
