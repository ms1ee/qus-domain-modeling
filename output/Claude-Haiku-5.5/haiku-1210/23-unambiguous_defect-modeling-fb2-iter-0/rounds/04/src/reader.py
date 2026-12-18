"""Lexical analysis (tokenize) and syntax analysis (parsing) for PyCombinator."""

import string

from src.buffer import Buffer
from src.expr import Literal, Name, CallExpr, LambdaExpr

DELIMITERS = ("(", ")", ",", ":")
KEYWORDS = ("lambda",)
OPERATOR_TOKENS = ("**", "//", "+", "-", "*", "/", "%")

# Infix operator token -> built-in function name.
_BINARY_NAMES = {
    "+": "add",
    "-": "sub",
    "*": "mul",
    "/": "div",
    "//": "floordiv",
    "%": "mod",
}

_NAME_START = string.ascii_letters + "_"
_NAME_CHARS = _NAME_START + string.digits
_NUMERAL_CHARS = string.ascii_letters + string.digits + "._"
_DIGITS = string.digits

INCOMPLETE = "Incomplete expression"


def _parse_numeral(text):
    """Convert numeral text into a Python int or float, or raise SyntaxError.

    Supports decimal integers, base-prefixed integers (0x, 0o, 0b), underscores
    between digits, and floating-point numbers with optional exponents.
    """
    try:
        return int(text, 0)
    except ValueError:
        pass
    try:
        return int(text, 10)
    except ValueError:
        pass
    try:
        return float(text)
    except ValueError:
        raise SyntaxError(f"'{text}' is not a numeral")


def _sign_allowed(prev):
    """A leading sign starts a numeral only where a value is expected."""
    if prev is None:
        return True
    if isinstance(prev, str):
        return prev in ("(", ",", ":") or prev in OPERATOR_TOKENS
    return False


def tokenize(s):
    """Split source text into tokens.

    Numeral tokens are returned as Python numbers (int or float); every other
    token (delimiters, operators, the keyword 'lambda', identifiers) is returned
    as str. Whitespace is skipped.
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

        # Signed numerals, e.g. -3 or +.5 where a value is expected.
        if c in "+-" and i + 1 < n and (
                s[i + 1] in _DIGITS
                or (s[i + 1] == "." and i + 2 < n and s[i + 2] in _DIGITS)):
            if _sign_allowed(tokens[-1] if tokens else None):
                start = i
                i += 2  # sign and first character (digit or '.')
                while i < n:
                    ch = s[i]
                    if ch in _NUMERAL_CHARS:
                        i += 1
                    elif ch in "+-" and s[i - 1] in "eE":
                        i += 1
                    else:
                        break
                tokens.append(_parse_numeral(s[start:i]))
                continue

        if c in _DIGITS or (c == "." and i + 1 < n and s[i + 1] in _DIGITS):
            start = i
            i += 1
            while i < n:
                ch = s[i]
                if ch in _NUMERAL_CHARS:
                    i += 1
                elif ch in "+-" and s[i - 1] in "eE":
                    i += 1
                else:
                    break
            tokens.append(_parse_numeral(s[start:i]))
            continue

        if s[i:i + 2] in ("**", "//"):
            tokens.append(s[i:i + 2])
            i += 2
            continue
        if c in OPERATOR_TOKENS:
            tokens.append(c)
            i += 1
            continue

        if c in _NAME_START:
            start = i
            i += 1
            while i < n and s[i] in _NAME_CHARS:
                i += 1
            tokens.append(s[start:i])
            continue
        raise SyntaxError(f"'{c}' is not a token")
    return tokens


def next_token(src: Buffer):
    """Consume and return the next token of the buffer.

    Raises SyntaxError("Incomplete expression") if no tokens remain.
    """
    if not src.has_more():
        raise SyntaxError(INCOMPLETE)
    return src.pop()


def _expect(src: Buffer, expected):
    """Consume the next token, which must equal `expected`."""
    current = src.current()
    if current is None:
        raise SyntaxError(INCOMPLETE)
    if current != expected:
        raise SyntaxError(f"Unexpected token '{current}'")
    next_token(src)


def _is_number(token):
    return isinstance(token, (int, float)) and not isinstance(token, bool)


def _is_name(token):
    return isinstance(token, str) and token.isidentifier() and token not in KEYWORDS


def _is_operator(token):
    return isinstance(token, str) and token in OPERATOR_TOKENS


def _parse_lambda(src: Buffer):
    """lambda [param {, param}]: expr"""
    next_token(src)  # consume 'lambda'
    parameters = []
    current = src.current()
    if current is None:
        raise SyntaxError(INCOMPLETE)
    if current != ":":
        while True:
            current = src.current()
            if current is None:
                raise SyntaxError(INCOMPLETE)
            if not _is_name(current):
                raise SyntaxError(f"Unexpected token '{current}'")
            if current in parameters:
                raise SyntaxError(f"Duplicate parameter '{current}'")
            parameters.append(current)
            next_token(src)
            if src.current() == ",":
                next_token(src)
                continue
            break
    _expect(src, ":")
    body = _parse_expr(src)
    return LambdaExpr(parameters, body)


def _parse_primary(src: Buffer):
    """Parse a literal, a name, an operator name, a parenthesized expression or a lambda."""
    token = src.current()
    if token is None:
        raise SyntaxError(INCOMPLETE)
    if _is_number(token):
        next_token(src)
        return Literal(token)
    if token == "(":
        next_token(src)
        expr = _parse_expr(src)
        _expect(src, ")")
        return expr
    if token == "lambda":
        return _parse_lambda(src)
    if _is_name(token):
        next_token(src)
        return Name(token)
    if _is_operator(token):
        next_token(src)
        return Name(token)
    raise SyntaxError(f"Unexpected token '{token}'")


def _parse_postfix(src: Buffer):
    """postfix := primary { '(' [expr {',' expr}] ')' }"""
    expr = _parse_primary(src)
    while src.current() == "(":
        next_token(src)  # consume '('
        operands = []
        if src.current() != ")":
            operands.append(_parse_expr(src))
            while src.current() == ",":
                next_token(src)
                operands.append(_parse_expr(src))
        _expect(src, ")")
        expr = CallExpr(expr, operands)
    return expr


def _parse_unary(src: Buffer):
    """unary := '-' unary | '+' unary | postfix"""
    token = src.current()
    if token == "-":
        next_token(src)
        return CallExpr(Name("neg"), [_parse_unary(src)])
    if token == "+":
        next_token(src)
        return _parse_unary(src)
    return _parse_postfix(src)


def _parse_power(src: Buffer):
    """power := unary ['**' power]"""
    base = _parse_unary(src)
    if src.current() == "**":
        next_token(src)
        exponent = _parse_power(src)
        return CallExpr(Name("power"), [base, exponent])
    return base


def _parse_term(src: Buffer):
    """term := power { ('*' | '/' | '//' | '%') power }"""
    expr = _parse_power(src)
    while src.current() in ("*", "/", "//", "%"):
        op = next_token(src)
        right = _parse_power(src)
        expr = CallExpr(Name(_BINARY_NAMES[op]), [expr, right])
    return expr


def _parse_sum(src: Buffer):
    """sum := term { ('+' | '-') term }"""
    expr = _parse_term(src)
    while src.current() in ("+", "-"):
        op = next_token(src)
        right = _parse_term(src)
        expr = CallExpr(Name(_BINARY_NAMES[op]), [expr, right])
    return expr


def _parse_expr(src: Buffer):
    """expr := sum"""
    return _parse_sum(src)


def read(s: str):
    """Tokenize the string and parse exactly one expression from it."""
    src = Buffer(tokenize(s))
    if not src.has_more():
        raise SyntaxError(INCOMPLETE)
    expr = _parse_expr(src)
    if src.has_more():
        raise SyntaxError(f"Unexpected token '{src.current()}'")
    return expr
