"""Lexical analysis (tokenize) and syntax analysis (parse) for PyCombinator."""

import re

from src.buffer import Buffer
from src.expr import CallExpr, LambdaExpr, Literal, Name

INCOMPLETE = "Incomplete expression"

_DIGITS = "0123456789"
_LETTERS = "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ"
_IDENT_START = _LETTERS + "_"
_IDENT_CHARS = _LETTERS + _DIGITS + "_"
_WORD_CHARS = _LETTERS + _DIGITS + "_."
_DELIMITERS = "(),:"
_OPERATOR_SET = {"+", "-", "*", "/", "//", "%", "**"}

_INT_RE = re.compile(r"[+-]?\d+(_\d+)*")
_RADIX_RE = re.compile(r"[+-]?0[xXoObB][0-9a-fA-F]+(_[0-9a-fA-F]+)*")
_FLOAT_RE = re.compile(
    r"[+-]?(\d+(_\d+)*\.?(\d+(_\d+)*)?|\.\d+(_\d+)*)([eE][+-]?\d+(_\d+)*)?"
)
_IDENT_RE = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")
_RESERVED = {"lambda"}


def _parse_numeral(word):
    """Return the Python number for a numeral word, or None if it is malformed."""
    if _INT_RE.fullmatch(word):
        return int(word)
    if _RADIX_RE.fullmatch(word):
        try:
            return int(word, 0)
        except ValueError:
            return None
    if _FLOAT_RE.fullmatch(word):
        try:
            return float(word)
        except ValueError:
            return None
    return None


def _looks_decimal(word):
    body = word.lstrip("+-")
    return bool(body) and (body[0] in _DIGITS or body[0] == ".")


def _scan_numeral(s, i):
    """Return the end index of a numeral starting at index i (may start with a sign)."""
    n = len(s)
    j = i
    if j < n and s[j] in "+-":
        j += 1
    while j < n:
        ch = s[j]
        if ch in _WORD_CHARS:
            j += 1
        elif ch in "+-" and s[j - 1] in "eE" and _looks_decimal(s[i:j]):
            j += 1
        else:
            break
    return j


def _starts_numeral(s, k):
    n = len(s)
    if k >= n:
        return False
    if s[k] in _DIGITS:
        return True
    return s[k] == "." and k + 1 < n and s[k + 1] in _DIGITS


def _unary_context(tokens):
    """True if a '+' or '-' at this point may begin a signed numeral."""
    if not tokens:
        return True
    prev = tokens[-1]
    if isinstance(prev, str):
        return prev in ("(", ",", ":") or prev in _OPERATOR_SET
    return False


def _read_numeral_at(s, i, tokens):
    j = _scan_numeral(s, i)
    word = s[i:j]
    value = _parse_numeral(word)
    if value is None:
        raise SyntaxError(f"'{word}' is not a numeral")
    tokens.append(value)
    return j


def tokenize(s):
    """Split a source string into tokens.

    Numerals become Python int/float values; every other token is a str.
    Raises SyntaxError for characters that cannot start a token and for
    malformed numerals.
    """
    tokens = []
    i = 0
    n = len(s)
    while i < n:
        c = s[i]
        if c.isspace():
            i += 1
            continue
        if c in _DELIMITERS:
            tokens.append(c)
            i += 1
            continue
        if c in _IDENT_START:
            j = i
            while j < n and s[j] in _IDENT_CHARS:
                j += 1
            tokens.append(s[i:j])
            i = j
            continue
        if c in _DIGITS or c == ".":
            i = _read_numeral_at(s, i, tokens)
            continue
        if c in "+-":
            if _starts_numeral(s, i + 1) and _unary_context(tokens):
                i = _read_numeral_at(s, i, tokens)
                continue
            tokens.append(c)
            i += 1
            continue
        if c in "*/":
            if s.startswith(c * 2, i):
                tokens.append(c * 2)
                i += 2
            else:
                tokens.append(c)
                i += 1
            continue
        if c == "%":
            tokens.append(c)
            i += 1
            continue
        raise SyntaxError(f"'{c}' is not a token")
    return tokens


def next_token(src: Buffer):
    """Consume and return the next token of the buffer.

    Raises SyntaxError("Incomplete expression") if the input has ended.
    """
    if not src.has_more():
        raise SyntaxError(INCOMPLETE)
    return src.pop()


def _is_number(token):
    return isinstance(token, (int, float)) and not isinstance(token, bool)


def _is_identifier(token):
    return (
        isinstance(token, str)
        and token not in _RESERVED
        and _IDENT_RE.fullmatch(token) is not None
    )


def _unexpected(token):
    return SyntaxError(f"Unexpected token '{token}'")


def _expect(src, expected):
    token = src.current()
    if token is None:
        raise SyntaxError(INCOMPLETE)
    if token != expected:
        raise SyntaxError(f"Unexpected token '{token}', expected '{expected}'")
    src.pop()


def _read_expr(src):
    """expr := 'lambda' params ':' expr | additive"""
    if src.current() == "lambda":
        next_token(src)
        return _read_lambda(src)
    return _read_additive(src)


def _read_additive(src):
    """additive := term (('+' | '-') term)*"""
    left = _read_term(src)
    while src.current() in ("+", "-"):
        op = next_token(src)
        right = _read_term(src)
        left = CallExpr(Name(op), [left, right])
    return left


def _read_term(src):
    """term := unary (('*' | '/' | '//' | '%') unary)*"""
    left = _read_unary(src)
    while src.current() in ("*", "/", "//", "%"):
        op = next_token(src)
        right = _read_unary(src)
        left = CallExpr(Name(op), [left, right])
    return left


def _read_unary(src):
    """unary := ('-' | '+') unary | power"""
    if src.current() in ("-", "+"):
        op = next_token(src)
        return CallExpr(Name(op), [_read_unary(src)])
    return _read_power(src)


def _read_power(src):
    """power := postfix ('**' unary)?"""
    base = _read_postfix(src)
    if src.current() == "**":
        next_token(src)
        exponent = _read_unary(src)
        return CallExpr(Name("**"), [base, exponent])
    return base


def _read_postfix(src):
    """postfix := atom ('(' operands ')')*"""
    expr = _read_atom(src)
    while src.current() == "(":
        next_token(src)
        operands = _read_operands(src)
        expr = CallExpr(expr, operands)
    return expr


def _read_atom(src):
    """atom := numeral | identifier | '(' expr ')'"""
    token = next_token(src)
    if _is_number(token):
        return Literal(token)
    if token == "(":
        expr = _read_expr(src)
        _expect(src, ")")
        return expr
    if _is_identifier(token):
        return Name(token)
    raise _unexpected(token)


def _read_operands(src):
    """Read call operands after '(' up to and including the matching ')'."""
    operands = []
    if src.current() == ")":
        next_token(src)
        return operands
    while True:
        operands.append(_read_expr(src))
        token = src.current()
        if token is None:
            raise SyntaxError(INCOMPLETE)
        if token == ",":
            src.pop()
            continue
        if token == ")":
            src.pop()
            return operands
        raise _unexpected(token)


def _read_lambda(src):
    """Read 'params ':' expr' after the 'lambda' keyword."""
    params = []
    if src.current() != ":":
        while True:
            token = next_token(src)
            if not _is_identifier(token):
                raise SyntaxError(
                    f"Unexpected token '{token}', expected a parameter name"
                )
            if token in params:
                raise SyntaxError(f"Duplicate parameter '{token}'")
            params.append(token)
            if src.current() == ",":
                src.pop()
                continue
            break
    _expect(src, ":")
    body = _read_expr(src)
    return LambdaExpr(params, body)


def read(s: str):
    """Tokenize the string and parse exactly one expression from it."""
    tokens = tokenize(s)
    src = Buffer(tokens)
    expr = _read_expr(src)
    if src.has_more():
        raise _unexpected(src.current())
    return expr
