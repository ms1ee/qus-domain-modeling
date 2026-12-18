"""Lexical and syntactic analysis for PyCombinator.

The lexer turns source text into a list of tokens. Numerals become Python
numbers, every other token becomes a str. The parser turns a token buffer
into an expression tree (see src.expr). Infix operators are desugared into
CallExpr nodes whose operator is a Name of the operator symbol.
"""

import re
import string

from src.buffer import Buffer
from src.expr import Literal, Name, CallExpr, LambdaExpr

DELIMITERS = ("(", ")", ",", ":")
KEYWORD_LAMBDA = "lambda"
INCOMPLETE_MESSAGE = "Incomplete expression"

# Operator symbols; longer ones must come first so they are matched greedily.
_OPERATORS = ("**", "//", "==", "!=", "<=", ">=", "+", "-", "*", "/", "%", "<", ">")

# Binary operator levels, from lowest to highest precedence (all left-associative).
_BINARY_LEVELS = (
    ("==", "!=", "<", "<=", ">", ">="),
    ("+", "-"),
    ("*", "/", "//", "%"),
)

_DIGIT_GROUP = r"[0-9](?:_?[0-9])*"
_DEC_RE = re.compile(
    r"(?:" + _DIGIT_GROUP + r"(?:\.(?:" + _DIGIT_GROUP + r")?)?|\." + _DIGIT_GROUP + r")"
    r"(?:[eE][+-]?" + _DIGIT_GROUP + r")?"
)
_RADIX_RE = re.compile(
    r"0[xX][0-9a-fA-F](?:_?[0-9a-fA-F])*"
    r"|0[oO][0-7](?:_?[0-7])*"
    r"|0[bB][01](?:_?[01])*"
)
_IDENT_START = frozenset(string.ascii_letters + "_")
_IDENT_CHARS = frozenset(string.ascii_letters + string.digits + "_")
_DIGITS = frozenset(string.digits)


# ---------------------------------------------------------------------------
# Lexer
# ---------------------------------------------------------------------------

def _parse_numeral(text):
    """Convert numeral text (unsigned) into an int or float, or raise SyntaxError."""
    if _RADIX_RE.fullmatch(text):
        return int(text, 0)
    if _DEC_RE.fullmatch(text):
        clean = text.replace("_", "")
        if any(ch in clean for ch in ".eE"):
            return float(clean)
        return int(clean)
    raise SyntaxError(f"'{text}' is not a numeral")


def _scan_numeral(s, start):
    """Return the end index of the numeral-like run starting at start."""
    j = start
    n = len(s)
    while j < n:
        ch = s[j]
        if ch.isalnum() or ch in "._":
            j += 1
        elif ch in "+-" and j > start and s[j - 1] in "eE":
            j += 1
        else:
            break
    return j


def _is_unary_context(tokens):
    """True if a '+' or '-' at this point is a sign rather than a binary operator."""
    if not tokens:
        return True
    last = tokens[-1]
    if isinstance(last, str):
        if last == ")":
            return False
        if last[0] in _IDENT_START:
            return False
        return True
    return False


def tokenize(s):
    """Split source text into tokens.

    Numerals are returned as Python int/float values. A '+' or '-' directly
    before a numeral is treated as part of it when it appears in a unary
    position. Other operator symbols, delimiters and identifiers/keywords are
    returned as str. Whitespace is skipped.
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
        elif (c in "+-" and _is_unary_context(tokens) and i + 1 < n
              and (s[i + 1] in _DIGITS
                   or (s[i + 1] == "." and i + 2 < n and s[i + 2] in _DIGITS))):
            j = _scan_numeral(s, i + 1)
            value = _parse_numeral(s[i + 1:j])
            if c == "-":
                value = -value
            tokens.append(value)
            i = j
        elif c in _DIGITS or (c == "." and i + 1 < n and s[i + 1] in _DIGITS):
            j = _scan_numeral(s, i)
            tokens.append(_parse_numeral(s[i:j]))
            i = j
        elif c in _IDENT_START:
            j = i + 1
            while j < n and s[j] in _IDENT_CHARS:
                j += 1
            tokens.append(s[i:j])
            i = j
        else:
            for op in _OPERATORS:
                if s.startswith(op, i):
                    tokens.append(op)
                    i += len(op)
                    break
            else:
                raise SyntaxError(f"'{c}' is not a token")
    return tokens


def next_token(src):
    """Consume and return the next token from the buffer src."""
    return src.pop()


# ---------------------------------------------------------------------------
# Parser
# ---------------------------------------------------------------------------

def _is_number(token):
    return isinstance(token, (int, float)) and not isinstance(token, bool)


def _is_name(token):
    return (isinstance(token, str)
            and token not in DELIMITERS
            and token != KEYWORD_LAMBDA)


def _unexpected(token):
    raise SyntaxError(f"Unexpected '{token}'")


def _expect(src, expected):
    token = next_token(src)
    if token != expected:
        _unexpected(token)


def _peek(src, offset):
    """Return the token offset positions after the current one, or None."""
    index = src.index + offset
    if index < len(src.tokens):
        return src.tokens[index]
    return None


def _read_operands(src):
    """Read call operands after the opening parenthesis has been consumed."""
    operands = []
    if src.has_more() and src.current() == ")":
        next_token(src)
        return operands
    while True:
        operands.append(read_expr(src))
        token = next_token(src)
        if token == ")":
            return operands
        if token != ",":
            _unexpected(token)


def _read_lambda(src):
    """Read 'lambda [params]: body' after the keyword has been consumed."""
    parameters = []
    token = next_token(src)
    if token != ":":
        while True:
            if not _is_name(token):
                _unexpected(token)
            parameters.append(token)
            token = next_token(src)
            if token == ":":
                break
            if token != ",":
                _unexpected(token)
            token = next_token(src)
    body = read_expr(src)
    return LambdaExpr(parameters, body)


def _read_primary(src):
    """Parse an atom (literal, name, lambda, parenthesized expression) with calls."""
    token = next_token(src)
    if _is_number(token):
        expr = Literal(token)
    elif token == KEYWORD_LAMBDA:
        expr = _read_lambda(src)
    elif token == "(":
        expr = read_expr(src)
        _expect(src, ")")
    elif _is_name(token):
        expr = Name(token)
    else:
        _unexpected(token)

    # Postfix call expressions: f(a, b)(c) ...
    while src.has_more() and src.current() == "(":
        next_token(src)
        operands = _read_operands(src)
        expr = CallExpr(expr, operands)
    return expr


def _read_power(src):
    """Parse a primary optionally followed by '** exponent' (right-associative)."""
    base = _read_primary(src)
    if src.has_more() and src.current() == "**":
        next_token(src)
        exponent = _read_unary(src)
        return CallExpr(Name("**"), [base, exponent])
    return base


def _read_unary(src):
    """Parse prefix '+' or '-' applied to a unary expression."""
    if (src.has_more() and src.current() in ("-", "+")
            and _peek(src, 1) != "("):
        op = next_token(src)
        return CallExpr(Name(op), [_read_unary(src)])
    return _read_power(src)


def _read_binary(src, level):
    """Parse left-associative binary operators at the given precedence level."""
    if level == len(_BINARY_LEVELS):
        return _read_unary(src)
    operators = _BINARY_LEVELS[level]
    left = _read_binary(src, level + 1)
    while src.has_more() and src.current() in operators:
        op = next_token(src)
        right = _read_binary(src, level + 1)
        left = CallExpr(Name(op), [left, right])
    return left


def read_expr(src):
    """Parse one expression from the buffer src."""
    return _read_binary(src, 0)


def read(s):
    """Tokenize the string s and parse exactly one expression from it."""
    src = Buffer(tokenize(s))
    if not src.has_more():
        raise SyntaxError(INCOMPLETE_MESSAGE)
    expr = read_expr(src)
    if src.has_more():
        raise SyntaxError(f"Unexpected '{src.current()}' after the end of expression")
    return expr
