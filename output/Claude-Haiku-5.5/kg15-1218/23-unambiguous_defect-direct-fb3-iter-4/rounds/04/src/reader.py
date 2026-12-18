"""Lexical analysis and syntax analysis for PyCombinator.

Grammar (informal):

    expr      := 'lambda' [params] ':' expr
               | sum
    sum       := term ( ('+' | '-') term )*
    term      := unary ( ('*' | '/' | '//' | '%') unary )*
    unary     := '-' unary | '+' unary | power
    power     := primary [ '**' unary ]
    primary   := atom ( '(' [operands] ')' )*
    atom      := NUMBER | NAME | '(' expr ')' | lambda-expr
    params    := NAME ( ',' NAME )*
    operands  := expr ( ',' expr )*
"""

import string

from .buffer import Buffer
from .expr import Literal, Name, CallExpr, LambdaExpr

INCOMPLETE_MESSAGE = "Incomplete expression"

DELIMITERS = "(),:"
KEYWORDS = ("lambda",)
DIGITS = string.digits
NAME_START = string.ascii_letters + "_"
NAME_CHARS = NAME_START + string.digits
NUMERAL_CHARS = string.ascii_letters + string.digits + "."
EXPONENT_SIGN_CHARS = "+-"


def _syntax_error(message, position=None):
    """Create a SyntaxError whose message is exactly `message`.

    The optional position (0-based index into the source text) is attached
    as an attribute so that callers can display the error location.
    """
    err = SyntaxError(message)
    err.position = position
    return err


def _parse_numeral(text, position):
    """Convert numeral text to a Python int or float."""
    try:
        return int(text)
    except ValueError:
        pass
    try:
        return float(text)
    except ValueError:
        raise _syntax_error(f"'{text}' is not a numeral", position)


def _is_name(token):
    """Return True if token is a valid identifier (not a keyword)."""
    return (
        isinstance(token, str)
        and token not in KEYWORDS
        and len(token) > 0
        and token[0] in NAME_START
    )


def _scan_numeral(s, start):
    """Return the end index of an unsigned numeral beginning at `start`.

    A sign is allowed only right after an exponent marker ('e' or 'E').
    """
    n = len(s)
    j = start + 1
    while j < n:
        ch = s[j]
        if ch in NUMERAL_CHARS:
            j += 1
        elif ch in EXPONENT_SIGN_CHARS and s[j - 1] in "eE":
            j += 1
        else:
            break
    return j


def tokenize(s):
    """Split a string into tokens.

    Numeral tokens are returned as Python numbers (unsigned; a leading minus
    is a separate operator token). Every other token is returned as a string
    (identifiers, keywords, delimiters and operators). Whitespace is skipped.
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
        if c in NAME_START:
            j = i + 1
            while j < n and s[j] in NAME_CHARS:
                j += 1
            tokens.append(s[i:j])
            i = j
            continue
        starts_numeral = c in DIGITS or (
            c == "." and i + 1 < n and s[i + 1] in DIGITS
        )
        if starts_numeral:
            j = _scan_numeral(s, i)
            tokens.append(_parse_numeral(s[i:j], i))
            i = j
            continue
        if s.startswith("**", i) or s.startswith("//", i):
            tokens.append(s[i:i + 2])
            i += 2
            continue
        if c in "+-*/%":
            tokens.append(c)
            i += 1
            continue
        raise _syntax_error(f"'{c}' is not a token", i)
    return tokens


def next_token(src):
    """Consume and return the next token of the buffer.

    Raises SyntaxError("Incomplete expression") if no token is left.
    """
    token = src.pop()
    if token is None:
        raise SyntaxError(INCOMPLETE_MESSAGE)
    return token


def _read_lambda(src):
    """Parse 'lambda [params] : expr'. The 'lambda' token is still current."""
    next_token(src)  # consume 'lambda'
    parameters = []
    token = next_token(src)
    if token != ":":
        while True:
            if not _is_name(token):
                raise SyntaxError(f"'{token}' is not a parameter name")
            parameters.append(token)
            token = next_token(src)
            if token == ":":
                break
            if token != ",":
                raise SyntaxError(f"Unexpected token '{token}'")
            token = next_token(src)
    body = _read_expr(src)
    return LambdaExpr(parameters, body)


def _read_operands(src):
    """Parse call operands after '(' has been consumed, through the ')'."""
    operands = []
    if src.current() == ")":
        src.pop()
        return operands
    while True:
        operands.append(_read_expr(src))
        token = next_token(src)
        if token == ")":
            return operands
        if token != ",":
            raise SyntaxError(f"Unexpected token '{token}'")


def _read_atom(src):
    """Parse a literal, a name, a lambda, or a parenthesized expression."""
    current = src.current()
    if current is None:
        raise SyntaxError(INCOMPLETE_MESSAGE)
    if current == "lambda":
        return _read_lambda(src)
    token = next_token(src)
    if isinstance(token, (int, float)):
        return Literal(token)
    if _is_name(token):
        return Name(token)
    if token == "(":
        expr = _read_expr(src)
        closing = next_token(src)
        if closing != ")":
            raise SyntaxError(f"Unexpected token '{closing}'")
        return expr
    raise SyntaxError(f"Unexpected token '{token}'")


def _read_primary(src):
    """Parse an atom followed by any number of call suffixes."""
    expr = _read_atom(src)
    while src.current() == "(":
        src.pop()
        operands = _read_operands(src)
        expr = CallExpr(expr, operands)
    return expr


def _read_power(src):
    """Parse 'primary [** unary]' (right-associative)."""
    base = _read_primary(src)
    if src.current() == "**":
        src.pop()
        exponent = _read_unary(src)
        return CallExpr(Name("**"), [base, exponent])
    return base


def _read_unary(src):
    """Parse prefix '+' and '-' operators."""
    token = src.current()
    if token == "-":
        src.pop()
        return CallExpr(Name("-"), [_read_unary(src)])
    if token == "+":
        src.pop()
        return _read_unary(src)
    return _read_power(src)


def _read_term(src):
    """Parse multiplicative operators."""
    expr = _read_unary(src)
    while src.current() in ("*", "/", "//", "%"):
        op = src.pop()
        right = _read_unary(src)
        expr = CallExpr(Name(op), [expr, right])
    return expr


def _read_sum(src):
    """Parse additive operators."""
    expr = _read_term(src)
    while src.current() in ("+", "-"):
        op = src.pop()
        right = _read_term(src)
        expr = CallExpr(Name(op), [expr, right])
    return expr


def _read_expr(src):
    """Parse one expression from the buffer."""
    token = src.current()
    if token is None:
        raise SyntaxError(INCOMPLETE_MESSAGE)
    if token == "lambda":
        return _read_lambda(src)
    return _read_sum(src)


def read(s):
    """Tokenize the string and parse exactly one expression from it."""
    src = Buffer(tokenize(s))
    expr = _read_expr(src)
    if src.has_more():
        token = src.current()
        raise SyntaxError(f"Unexpected token '{token}' after expression")
    return expr
