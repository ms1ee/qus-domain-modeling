"""Lexical analysis and parsing for PyCombinator."""

import re

from src.buffer import Buffer
from src.expr import Literal, Name, CallExpr, LambdaExpr

DELIMITERS = ("(", ")", ",", ":")
OPERATORS = ("+", "-", "*", "/", "%")
TWO_CHAR_OPERATORS = ("//", "**")
KEYWORDS = ("lambda",)

_INTEGER_RE = re.compile(r"[0-9]+")
_FLOAT_RE = re.compile(
    r"(?:[0-9]+\.[0-9]*|\.[0-9]+)(?:[eE][+-]?[0-9]+)?|[0-9]+[eE][+-]?[0-9]+"
)


def _parse_numeral(text):
    """Convert numeral text (optionally signed) to an int or float, or raise SyntaxError."""
    body = text[1:] if text[:1] in ("+", "-") else text
    if _INTEGER_RE.fullmatch(body):
        return int(text)
    if _FLOAT_RE.fullmatch(body):
        return float(text)
    raise SyntaxError(f"'{text}' is not a numeral")


def _is_digit(ch):
    return "0" <= ch <= "9"


def _scan_numeral(s, start):
    """Return the end index of a numeral (without leading sign) starting at `start`."""
    j = start
    n = len(s)
    while j < n:
        ch = s[j]
        if ch in "eE" and j + 1 < n and s[j + 1] in "+-":
            j += 2
        elif _is_digit(ch) or ch.isalpha() or ch in "._":
            j += 1
        else:
            break
    return j


def _starts_numeral(s, k):
    n = len(s)
    if k >= n:
        return False
    if _is_digit(s[k]):
        return True
    return s[k] == "." and k + 1 < n and _is_digit(s[k + 1])


def _follows_operand(tokens):
    """True if the last token ends an operand, so a following sign is a binary operator."""
    if not tokens:
        return False
    last = tokens[-1]
    if isinstance(last, (int, float)):
        return True
    if last == ")":
        return True
    if isinstance(last, str) and last and last not in KEYWORDS:
        return last[0].isalpha() or last[0] == "_"
    return False


def tokenize(s):
    """Split a string into tokens. Numerals become Python numbers; others are strings."""
    tokens = []
    i = 0
    n = len(s)
    while i < n:
        c = s[i]
        if c.isspace():
            i += 1
            continue
        if s[i:i + 2] in TWO_CHAR_OPERATORS:
            tokens.append(s[i:i + 2])
            i += 2
            continue
        if c in "+-" and _starts_numeral(s, i + 1) and not _follows_operand(tokens):
            j = _scan_numeral(s, i + 1)
            tokens.append(_parse_numeral(s[i:j]))
            i = j
            continue
        if c in DELIMITERS or c in OPERATORS:
            tokens.append(c)
            i += 1
        elif _starts_numeral(s, i):
            j = _scan_numeral(s, i)
            tokens.append(_parse_numeral(s[i:j]))
            i = j
        elif c.isalpha() or c == "_":
            j = i
            while j < n and (s[j].isalnum() or s[j] == "_"):
                j += 1
            tokens.append(s[i:j])
            i = j
        else:
            raise SyntaxError(f"'{c}' is not a token")
    return tokens


def next_token(src: Buffer):
    """Consume and return the next token; raise SyntaxError if input is exhausted."""
    if not src.has_more():
        raise SyntaxError("Incomplete expression")
    return src.pop()


def _is_number(token):
    return isinstance(token, (int, float))


def _is_identifier(token):
    if not isinstance(token, str) or not token:
        return False
    if token in KEYWORDS or token in DELIMITERS or token in OPERATORS or token in TWO_CHAR_OPERATORS:
        return False
    return token[0].isalpha() or token[0] == "_"


def _read_operands(src):
    """Read call operands after an opening '(' has been consumed, through the ')'."""
    operands = []
    if src.has_more() and src.current() == ")":
        src.pop()
        return operands
    while True:
        operands.append(_read_expr(src))
        token = next_token(src)
        if token == ")":
            return operands
        if token == ",":
            continue
        raise SyntaxError(f"Unexpected token '{token}'")


def _read_lambda(src):
    """Read a lambda expression after the 'lambda' keyword has been consumed."""
    parameters = []
    token = next_token(src)
    if token != ":":
        while True:
            if not _is_identifier(token):
                raise SyntaxError(f"Unexpected token '{token}'")
            parameters.append(token)
            token = next_token(src)
            if token == ":":
                break
            if token != ",":
                raise SyntaxError(f"Unexpected token '{token}'")
            token = next_token(src)
    body = _read_expr(src)
    return LambdaExpr(parameters, body)


def _read_primary(src):
    token = next_token(src)
    if _is_number(token):
        return Literal(token)
    if token == "(":
        expr = _read_expr(src)
        closing = next_token(src)
        if closing != ")":
            raise SyntaxError(f"Unexpected token '{closing}'")
        return expr
    if token == "lambda":
        return _read_lambda(src)
    if not isinstance(token, str) or token in DELIMITERS or token in KEYWORDS:
        raise SyntaxError(f"Unexpected token '{token}'")
    return Name(token)


def _read_expr(src):
    expr = _read_primary(src)
    while src.has_more() and src.current() == "(":
        src.pop()
        operands = _read_operands(src)
        expr = CallExpr(expr, operands)
    return expr


def read(s: str):
    """Tokenize the string and parse exactly one expression from it."""
    src = Buffer(tokenize(s))
    if not src.has_more():
        raise SyntaxError("Incomplete expression")
    expr = _read_expr(src)
    if src.has_more():
        raise SyntaxError(f"Unexpected token '{src.current()}'")
    return expr
