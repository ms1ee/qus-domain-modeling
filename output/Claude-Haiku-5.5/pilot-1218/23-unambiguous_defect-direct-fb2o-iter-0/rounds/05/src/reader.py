"""Lexical and syntactic analysis for PyCombinator.

Grammar (informal):

    expr        := term { ('+' | '-') term }
    term        := unary { ('*' | '/' | '%' | '//') unary }
    unary       := ('-' | '+') unary | power
    power       := primary [ '**' unary ]
    primary     := atom { '(' [ expr { ',' expr } ] ')' }
    atom        := NUMBER | NAME | '(' expr ')' | lambda_expr
    lambda_expr := 'lambda' [ NAME { ',' NAME } ] ':' expr

Infix and prefix operators are translated into calls to the built-in functions
of the corresponding names, e.g. `1 + 2` becomes
CallExpr(Name('+'), [Literal(1), Literal(2)]).
"""

import string

from src.buffer import Buffer
from src.expr import CallExpr, LambdaExpr, Literal, Name

_DELIMITERS = ("(", ")", ",", ":")
_OPERATORS = ("+", "-", "*", "/", "%", "**", "//")
_TERM_OPERATORS = ("*", "/", "%", "//")
_UNICODE_OPERATORS = {"×": "*", "÷": "/"}
_RESERVED = _DELIMITERS + _OPERATORS + ("lambda",)
_KEYWORD_LAMBDA = "lambda"
_DIGITS = "0123456789"
_LETTERS = string.ascii_letters


def _is_ident_start(c):
    return c in _LETTERS or c == "_"


def _is_ident_part(c):
    return c in _LETTERS or c in _DIGITS or c == "_"


def _is_numeral_part(c):
    return c in _LETTERS or c in _DIGITS or c in "._"


def _numeral_follows(s, k):
    """True if a numeral (digit, or '.' followed by digit) starts at index k."""
    if k >= len(s):
        return False
    if s[k] in _DIGITS:
        return True
    return s[k] == "." and k + 1 < len(s) and s[k + 1] in _DIGITS


def _scan_numeral(s, start):
    """Return the end index of a numeral whose first character is at start."""
    j = start + 1
    n = len(s)
    while j < n:
        d = s[j]
        if _is_numeral_part(d):
            j += 1
        elif d in "+-" and s[j - 1] in "eE" and not s[j - 1:j + 1].lower().startswith("0x"):
            j += 1
        else:
            break
    return j


def _parse_numeral(text):
    """Convert numeral text to a Python int or float, or raise SyntaxError."""
    try:
        return int(text, 0)
    except ValueError:
        pass
    try:
        return int(text)
    except ValueError:
        pass
    try:
        return float(text)
    except ValueError:
        raise SyntaxError(f"'{text}' is not a numeral") from None


def _ends_value(tokens):
    """True if the last token can end an operand (so a following sign is binary)."""
    if not tokens:
        return False
    last = tokens[-1]
    if not isinstance(last, str):
        return True
    if last == ")":
        return True
    return last != _KEYWORD_LAMBDA and _is_ident_start(last[0])


def tokenize(s):
    """Split a string into tokens.

    Numeral tokens are returned as Python numbers; every other token is a str.
    """
    tokens = []
    i = 0
    n = len(s)
    while i < n:
        c = s[i]
        if c.isspace():
            i += 1
            continue
        if c in _UNICODE_OPERATORS:
            tokens.append(_UNICODE_OPERATORS[c])
            i += 1
            continue
        if s[i:i + 2] in ("**", "//"):
            tokens.append(s[i:i + 2])
            i += 2
            continue
        if c in "+-" and _numeral_follows(s, i + 1) and not _ends_value(tokens):
            j = _scan_numeral(s, i + 1)
            tokens.append(_parse_numeral(s[i:j]))
            i = j
            continue
        if c in _DELIMITERS or c in _OPERATORS:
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
        if _numeral_follows(s, i):
            j = _scan_numeral(s, i)
            tokens.append(_parse_numeral(s[i:j]))
            i = j
            continue
        raise SyntaxError(f"'{c}' is not a token")
    return tokens


def next_token(src: Buffer):
    """Consume and return the next token from the buffer.

    Raises SyntaxError("Incomplete expression") if no tokens remain.
    """
    token = src.pop()
    if token is None:
        raise SyntaxError("Incomplete expression")
    return token


def _expect(src, delimiter):
    token = next_token(src)
    if token != delimiter:
        raise SyntaxError(f"Expected '{delimiter}' but got '{token}'")


def _read_operands(src):
    """Read call operands; the opening '(' has already been consumed."""
    operands = []
    if src.current() == ")":
        src.pop()
        return operands
    while True:
        operands.append(_read_expr(src))
        token = next_token(src)
        if token == ",":
            continue
        if token == ")":
            return operands
        raise SyntaxError(f"Expected ',' or ')' but got '{token}'")


def _read_lambda(src):
    """Read a lambda expression; the 'lambda' keyword has already been consumed."""
    parameters = []
    if src.current() != ":":
        while True:
            token = next_token(src)
            if not (isinstance(token, str) and token not in _RESERVED):
                raise SyntaxError(f"Expected parameter name but got '{token}'")
            parameters.append(token)
            if src.current() == ",":
                src.pop()
                continue
            break
    _expect(src, ":")
    body = _read_expr(src)
    return LambdaExpr(parameters, body)


def _read_atom(src):
    token = next_token(src)
    if isinstance(token, str) and token == _KEYWORD_LAMBDA:
        return _read_lambda(src)
    if isinstance(token, str) and token == "(":
        expr = _read_expr(src)
        _expect(src, ")")
        return expr
    if isinstance(token, str):
        if token in _RESERVED:
            raise SyntaxError(f"Unexpected token '{token}'")
        return Name(token)
    return Literal(token)


def _read_primary(src):
    expr = _read_atom(src)
    # Postfix call expressions: atom(args)(args)...
    while src.current() == "(":
        src.pop()
        operands = _read_operands(src)
        expr = CallExpr(expr, operands)
    return expr


def _read_power(src):
    base = _read_primary(src)
    if src.current() == "**":
        src.pop()
        return CallExpr(Name("**"), [base, _read_unary(src)])
    return base


def _read_unary(src):
    if src.current() in ("-", "+"):
        op = src.pop()
        return CallExpr(Name(op), [_read_unary(src)])
    return _read_power(src)


def _read_term(src):
    left = _read_unary(src)
    while src.current() in _TERM_OPERATORS:
        op = src.pop()
        right = _read_unary(src)
        left = CallExpr(Name(op), [left, right])
    return left


def _read_expr(src):
    left = _read_term(src)
    while src.current() in ("+", "-"):
        op = src.pop()
        right = _read_term(src)
        left = CallExpr(Name(op), [left, right])
    return left


def read(s: str):
    """Tokenize the string and parse exactly one expression from it."""
    src = Buffer(tokenize(s))
    expr = _read_expr(src)
    if src.current() is not None:
        raise SyntaxError(f"Unexpected token '{src.current()}' after expression")
    return expr
