"""Lexer and parser for PyCombinator.

tokenize converts source text into tokens; numerals become Python numbers and
every other token becomes a str. parse/read build expression trees.
"""

import re
import string

from src.buffer import Buffer
from src.expr import Literal, Name, CallExpr, LambdaExpr, Expr

DELIMITERS = frozenset("(),:")
SINGLE_OPERATORS = "+-*/%<>="
MULTI_OPERATORS = ("//", "**", "<=", ">=", "==", "!=")
OPERATOR_SET = frozenset(list(SINGLE_OPERATORS) + list(MULTI_OPERATORS))
DIGITS = "0123456789"
_NUMERAL_RE = re.compile(r"(?:[0-9]+\.?[0-9]*|\.[0-9]+)(?:[eE][+-]?[0-9]+)?")

# Binary operator precedence (higher binds tighter).
BINARY_PREC = {
    "+": 1,
    "-": 1,
    "*": 2,
    "/": 2,
    "//": 2,
    "%": 2,
    "**": 3,
}


def _sign_allowed(tokens):
    """A leading sign starts a numeral where an operand is expected."""
    if not tokens:
        return True
    prev = tokens[-1]
    return isinstance(prev, str) and (
        prev in OPERATOR_SET or prev in ("(", ",", ":", "lambda")
    )


def tokenize(s):
    """Split the string s into a list of tokens.

    Numeral tokens are returned as Python int or float; all other tokens
    (delimiters, operators, identifiers, the keyword 'lambda') are str.
    """
    tokens = []
    i = 0
    n = len(s)
    while i < n:
        ch = s[i]
        if ch.isspace():
            i += 1
            continue
        if ch in DELIMITERS:
            tokens.append(ch)
            i += 1
            continue

        starts_numeral = False
        if ch in DIGITS:
            starts_numeral = True
        elif ch == "." and i + 1 < n and s[i + 1] in DIGITS:
            starts_numeral = True
        elif ch in "+-" and i + 1 < n:
            j = i + 1
            if s[j] in DIGITS or (s[j] == "." and j + 1 < n and s[j + 1] in DIGITS):
                after_space = i > 0 and s[i - 1].isspace()
                prev_is_number = bool(tokens) and isinstance(tokens[-1], (int, float))
                if _sign_allowed(tokens) or (after_space and prev_is_number):
                    starts_numeral = True

        if starts_numeral:
            start = i
            i += 1
            while i < n:
                c = s[i]
                if c.isalnum() or c in "._":
                    i += 1
                elif c in "+-" and s[i - 1] in "eE":
                    i += 1
                else:
                    break
            text = s[start:i]
            body = text[1:] if text[0] in "+-" else text
            if not _NUMERAL_RE.fullmatch(body):
                raise SyntaxError(f"'{text}' is not a numeral")
            if any(c in body for c in ".eE"):
                tokens.append(float(text))
            else:
                tokens.append(int(text))
            continue

        matched_multi = False
        for op in MULTI_OPERATORS:
            if s.startswith(op, i):
                tokens.append(op)
                i += len(op)
                matched_multi = True
                break
        if matched_multi:
            continue

        if ch in SINGLE_OPERATORS:
            tokens.append(ch)
            i += 1
            continue

        if ch in string.ascii_letters or ch == "_":
            start = i
            i += 1
            while i < n and (s[i] in string.ascii_letters or s[i] in DIGITS or s[i] == "_"):
                i += 1
            tokens.append(s[start:i])
            continue

        raise SyntaxError(f"'{ch}' is not a token")
    return tokens


def next_token(src: Buffer):
    """Consume and return the next token from src, or None if none remain."""
    return src.pop()


def _is_identifier(tok):
    return (
        isinstance(tok, str)
        and tok != "lambda"
        and (tok[0] in string.ascii_letters or tok[0] == "_")
    )


def _expect(src, expected):
    tok = next_token(src)
    if tok is None:
        raise SyntaxError("Incomplete expression")
    if tok != expected:
        raise SyntaxError(f"Unexpected token '{tok}'")


def _parse_expr(src, min_prec=0):
    """Parse an expression, including infix binary operators."""
    left = _parse_postfix(src)
    while True:
        op = src.current()
        if not isinstance(op, str) or op not in BINARY_PREC:
            break
        prec = BINARY_PREC[op]
        if prec < min_prec:
            break
        src.pop()
        next_min = prec if op == "**" else prec + 1
        right = _parse_expr(src, next_min)
        left = CallExpr(Name(op), [left, right])
    return left


def _parse_postfix(src):
    """Parse an atom followed by any number of call suffixes."""
    expr = _parse_atom(src)
    while src.current() == "(":
        src.pop()
        operands = _parse_operands(src)
        expr = CallExpr(expr, operands)
    return expr


def _parse_atom(src):
    tok = next_token(src)
    if tok is None:
        raise SyntaxError("Incomplete expression")
    if isinstance(tok, (int, float)):
        return Literal(tok)
    if tok == "(":
        expr = _parse_expr(src)
        _expect(src, ")")
        return expr
    if tok == "lambda":
        return _parse_lambda(src)
    if _is_identifier(tok) or tok in OPERATOR_SET:
        return Name(tok)
    raise SyntaxError(f"Unexpected token '{tok}'")


def _parse_operands(src):
    """Parse call operands after the opening parenthesis has been consumed."""
    operands = []
    if src.current() == ")":
        src.pop()
        return operands
    while True:
        operands.append(_parse_expr(src))
        tok = next_token(src)
        if tok is None:
            raise SyntaxError("Incomplete expression")
        if tok == ")":
            return operands
        if tok != ",":
            raise SyntaxError(f"Unexpected token '{tok}'")


def _parse_lambda(src):
    """Parse 'lambda [params]: body' after the keyword has been consumed."""
    params = []
    if src.current() != ":":
        while True:
            tok = next_token(src)
            if tok is None:
                raise SyntaxError("Incomplete expression")
            if not _is_identifier(tok):
                raise SyntaxError(f"Unexpected token '{tok}'")
            params.append(tok)
            if src.current() == ",":
                src.pop()
                continue
            break
    _expect(src, ":")
    body = _parse_expr(src)
    return LambdaExpr(params, body)


def parse(src: Buffer) -> Expr:
    """Parse one expression from the token buffer src."""
    return _parse_expr(src)


def read(s: str) -> Expr:
    """Tokenize the string s and parse one expression from it."""
    return parse(Buffer(tokenize(s)))
