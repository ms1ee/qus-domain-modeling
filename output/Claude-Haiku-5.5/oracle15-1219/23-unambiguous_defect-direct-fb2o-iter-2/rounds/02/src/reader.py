"""Lexical and syntactic analysis for PyCombinator."""

import re

from src.buffer import Buffer
from src.expr import Literal, Name, CallExpr, LambdaExpr

DELIMITERS = ("(", ")", ",", ":")
KEYWORDS = ("lambda",)
OPERATOR_CHARS = "+-*/%<>=!&|^~"

_DEC = r"[0-9]+(?:_[0-9]+)*"
_NUMERAL_RE = re.compile(
    r"0[xX][0-9a-fA-F]+(?:_[0-9a-fA-F]+)*"
    r"|0[oO][0-7]+(?:_[0-7]+)*"
    r"|0[bB][01]+(?:_[01]+)*"
    + r"|" + _DEC + r"(?:\.(?:" + _DEC + r")?)?(?:[eE][+-]?" + _DEC + r")?"
    + r"|\." + _DEC + r"(?:[eE][+-]?" + _DEC + r")?"
)


def _parse_numeral(text):
    """Convert numeral text (optionally signed) into a Python int or float."""
    body = text[1:] if text[:1] in ("+", "-") else text
    if not _NUMERAL_RE.fullmatch(body):
        raise SyntaxError(f"'{text}' is not a numeral")
    clean = body.replace("_", "")
    if clean[:2].lower() in ("0x", "0o", "0b"):
        value = int(clean, 0)
    elif clean.isdigit():
        value = int(clean)
    else:
        value = float(clean)
    return -value if text[0] == "-" else value


def _is_digit(c):
    return "0" <= c <= "9"


def _scan_numeral(s, i):
    """Return the end index of a numeral starting at index i (may begin with a sign)."""
    n = len(s)
    j = i + 1 if s[i] in ("+", "-") else i
    start = j
    while j < n and (
        s[j].isalnum()
        or s[j] in "._"
        or (s[j] in "+-" and j > start and s[j - 1] in "eE")
    ):
        j += 1
    return j


def _ends_operand(tokens):
    """True if the previous token can end an operand (so a following sign is an operator)."""
    if not tokens:
        return False
    last = tokens[-1]
    if isinstance(last, (int, float)):
        return True
    if last == ")":
        return True
    if isinstance(last, str) and last not in DELIMITERS and last not in KEYWORDS:
        return True
    return False


def tokenize(s):
    """Split a string into tokens.

    Numerals become Python numbers; every other token becomes a str.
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
        signed = (
            c in "+-"
            and i + 1 < n
            and (_is_digit(s[i + 1]) or (s[i + 1] == "." and i + 2 < n and _is_digit(s[i + 2])))
            and not _ends_operand(tokens)
        )
        if signed or _is_digit(c) or (c == "." and i + 1 < n and _is_digit(s[i + 1])):
            j = _scan_numeral(s, i)
            tokens.append(_parse_numeral(s[i:j]))
            i = j
            continue
        if c.isalpha() or c == "_":
            j = i
            while j < n and (s[j].isalnum() or s[j] == "_"):
                j += 1
            tokens.append(s[i:j])
            i = j
            continue
        if c in OPERATOR_CHARS:
            j = i
            while j < n and s[j] in OPERATOR_CHARS:
                j += 1
            tokens.append(s[i:j])
            i = j
            continue
        raise SyntaxError(f"'{c}' is not a token")
    return tokens


def next_token(src: Buffer):
    """Consume and return the next token of the buffer."""
    if src.current() is None:
        raise SyntaxError("Incomplete expression")
    return src.pop()


def _is_name(tok):
    return isinstance(tok, str) and tok not in DELIMITERS and tok not in KEYWORDS


def _expect(src, expected):
    tok = next_token(src)
    if tok != expected:
        raise SyntaxError(f"Unexpected token '{tok}', expected '{expected}'")


def _read_operands(src):
    """Read call operands; the opening '(' has already been consumed."""
    operands = []
    if src.current() == ")":
        src.pop()
        return operands
    while True:
        operands.append(_read_expr(src))
        tok = next_token(src)
        if tok == ")":
            return operands
        if tok != ",":
            raise SyntaxError(f"Unexpected token '{tok}'")


def _read_lambda(src):
    """Read a lambda expression; the 'lambda' keyword has already been consumed."""
    params = []
    tok = next_token(src)
    if tok == ":":
        return LambdaExpr(params, _read_expr(src))
    while True:
        if not _is_name(tok):
            raise SyntaxError(f"Unexpected token '{tok}' in lambda parameters")
        params.append(tok)
        tok = next_token(src)
        if tok == ":":
            break
        if tok != ",":
            raise SyntaxError(f"Unexpected token '{tok}' in lambda parameters")
        tok = next_token(src)
    return LambdaExpr(params, _read_expr(src))


def _read_expr(src):
    """Parse one expression from the buffer."""
    tok = next_token(src)
    if tok == "lambda":
        expr = _read_lambda(src)
    elif tok == "(":
        expr = _read_expr(src)
        _expect(src, ")")
    elif isinstance(tok, str) and tok not in DELIMITERS and tok not in KEYWORDS:
        expr = Name(tok)
    elif isinstance(tok, (int, float)) and not isinstance(tok, bool):
        expr = Literal(tok)
    else:
        raise SyntaxError(f"Unexpected token '{tok}'")
    while src.current() == "(":
        src.pop()
        operands = _read_operands(src)
        expr = CallExpr(expr, operands)
    return expr


def read(s: str):
    """Tokenize the string and parse exactly one expression from it."""
    src = Buffer(tokenize(s))
    expr = _read_expr(src)
    if src.current() is not None:
        raise SyntaxError(f"Unexpected token '{src.current()}' after expression")
    return expr
