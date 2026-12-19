"""Lexer and parser for PyCombinator source text."""

import re

from src.buffer import Buffer
from src.expr import Literal, Name, CallExpr, LambdaExpr


_IDENTIFIER = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")
_NUMERAL = re.compile(r"[+-]?(?:[0-9]+\.?[0-9]*|\.[0-9]+)(?:[eE][+-]?[0-9]+)?")
_INTEGER = re.compile(r"[+-]?[0-9]+")
_NUMERAL_CHARS = frozenset(
    "0123456789abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ_."
)
_DIGITS = frozenset("0123456789")
_DELIMITERS = frozenset("(),:")
_KEYWORDS = frozenset({"lambda"})
_OPERATOR_NAMES = frozenset({"+", "-", "*", "/", "//", "%", "**"})

# operator -> (precedence, associativity)
_BINARY = {
    "+": (1, "left"),
    "-": (1, "left"),
    "*": (2, "left"),
    "/": (2, "left"),
    "//": (2, "left"),
    "%": (2, "left"),
    "**": (4, "right"),
}
_UNARY_PRECEDENCE = 3


def _parse_numeral(text):
    """Convert numeral text to an int or float, or raise SyntaxError."""
    if _NUMERAL.fullmatch(text) is None:
        raise SyntaxError(f"'{text}' is not a numeral")
    if _INTEGER.fullmatch(text):
        return int(text)
    return float(text)


def _ends_value(tok):
    """True if the token can end an operand (so a following sign is binary)."""
    if isinstance(tok, (int, float)):
        return True
    if isinstance(tok, str):
        if tok == ")":
            return True
        return _IDENTIFIER.fullmatch(tok) is not None and tok not in _KEYWORDS
    return False


def _signed_numeral_allowed(tokens, s, i):
    """True if the sign at s[i] starts a signed numeral rather than an operator."""
    n = len(s)
    if i + 1 >= n:
        return False
    nxt = s[i + 1]
    starts_number = nxt in _DIGITS or (
        nxt == "." and i + 2 < n and s[i + 2] in _DIGITS
    )
    if not starts_number:
        return False
    return not (tokens and _ends_value(tokens[-1]))


def tokenize(s):
    """Split source text into tokens.

    Numerals become Python numbers; every other token is a str.
    """
    tokens = []
    i = 0
    n = len(s)
    while i < n:
        c = s[i]
        if c.isspace():
            i += 1
        elif c in _DELIMITERS:
            tokens.append(c)
            i += 1
        elif (
            c in _DIGITS
            or (c == "." and i + 1 < n and s[i + 1] in _DIGITS)
            or (c in "+-" and _signed_numeral_allowed(tokens, s, i))
        ):
            start = i
            j = i + 1 if c in "+-" else i
            while j < n:
                ch = s[j]
                if ch in _NUMERAL_CHARS:
                    j += 1
                elif ch in "+-" and j > start and s[j - 1] in "eE":
                    j += 1
                else:
                    break
            tokens.append(_parse_numeral(s[start:j]))
            i = j
        elif c == "%":
            tokens.append(c)
            i += 1
        elif c in "+-":
            tokens.append(c)
            i += 1
        elif c in "*/":
            if i + 1 < n and s[i + 1] == c:
                tokens.append(c * 2)
                i += 2
            else:
                tokens.append(c)
                i += 1
        elif c == "_" or ("a" <= c <= "z") or ("A" <= c <= "Z"):
            m = _IDENTIFIER.match(s, i)
            tokens.append(m.group(0))
            i = m.end()
        else:
            raise SyntaxError(f"'{c}' is not a token")
    return tokens


def next_token(src: Buffer):
    """Consume and return the next token of the buffer."""
    tok = src.current()
    if tok is None:
        raise SyntaxError("Incomplete expression")
    src.pop()
    return tok


def _is_identifier(tok):
    return (
        isinstance(tok, str)
        and tok not in _KEYWORDS
        and tok not in _OPERATOR_NAMES
        and tok not in _DELIMITERS
        and _IDENTIFIER.fullmatch(tok) is not None
    )


def _is_operator_symbol(tok):
    return isinstance(tok, str) and tok in _OPERATOR_NAMES


def _expect(src: Buffer, expected):
    tok = next_token(src)
    if tok != expected:
        raise SyntaxError(f"Unexpected token '{tok}', expected '{expected}'")


def _peek_is_open_paren(src: Buffer):
    idx = src.index + 1
    return idx < len(src.tokens) and src.tokens[idx] == "("


def _parse_lambda(src: Buffer):
    next_token(src)  # consume 'lambda'
    params = []
    if src.current() != ":":
        while True:
            tok = next_token(src)
            if not _is_identifier(tok):
                raise SyntaxError(f"Unexpected token '{tok}'")
            params.append(tok)
            if src.current() == ",":
                src.pop()
                continue
            break
    _expect(src, ":")
    body = _parse_expression(src)
    return LambdaExpr(params, body)


def _parse_operands(src: Buffer):
    """Parse call arguments; the opening '(' has already been consumed."""
    operands = []
    if src.current() == ")":
        src.pop()
        return operands
    while True:
        operands.append(_parse_expression(src))
        tok = next_token(src)
        if tok == ")":
            return operands
        if tok != ",":
            raise SyntaxError(f"Unexpected token '{tok}'")


def _parse_prefix_call(src: Buffer):
    """Parse a Scheme-style prefix call '(op operand ...)'.

    The opening '(' has not been consumed yet and the next token is an operator symbol.
    """
    src.pop()  # '('
    op = src.pop()
    operands = []
    while True:
        tok = src.current()
        if tok is None:
            raise SyntaxError("Incomplete expression")
        if tok == ")":
            src.pop()
            return CallExpr(Name(op), operands)
        if tok == ",":
            src.pop()
            continue
        operands.append(_parse_expression(src))


def _parse_primary(src: Buffer):
    tok = src.current()
    if tok is None:
        raise SyntaxError("Incomplete expression")
    if isinstance(tok, (int, float)):
        src.pop()
        return Literal(tok)
    if tok == "lambda":
        return _parse_lambda(src)
    if tok == "(":
        if src.index + 1 < len(src.tokens) and _is_operator_symbol(src.tokens[src.index + 1]):
            return _parse_prefix_call(src)
        src.pop()
        expr = _parse_expression(src)
        _expect(src, ")")
        return expr
    if _is_identifier(tok) or _is_operator_symbol(tok):
        src.pop()
        return Name(tok)
    raise SyntaxError(f"Unexpected token '{tok}'")


def _parse_postfix(src: Buffer):
    expr = _parse_primary(src)
    while src.current() == "(":
        src.pop()
        expr = CallExpr(expr, _parse_operands(src))
    return expr


def _parse_unary(src: Buffer):
    tok = src.current()
    if isinstance(tok, str) and tok in ("+", "-") and not _peek_is_open_paren(src):
        src.pop()
        operand = _parse_binary(src, _UNARY_PRECEDENCE)
        return CallExpr(Name(tok), [operand])
    return _parse_postfix(src)


def _parse_binary(src: Buffer, min_prec):
    left = _parse_unary(src)
    while True:
        tok = src.current()
        if not (isinstance(tok, str) and tok in _BINARY):
            break
        prec, assoc = _BINARY[tok]
        if prec < min_prec:
            break
        src.pop()
        next_min = prec + 1 if assoc == "left" else prec
        right = _parse_binary(src, next_min)
        left = CallExpr(Name(tok), [left, right])
    return left


def _parse_expression(src: Buffer):
    return _parse_binary(src, 1)


def parse(src: Buffer):
    """Parse one expression from a token buffer, leaving any remaining tokens."""
    return _parse_expression(src)


def read(s: str):
    """Tokenize the string and parse one expression from it."""
    return parse(Buffer(tokenize(s)))
