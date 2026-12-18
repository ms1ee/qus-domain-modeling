"""Lexical analysis and syntax analysis for PyCombinator."""
import re
import string

from src.buffer import Buffer
from src.expr import CallExpr, LambdaExpr, Literal, Name

_WHITESPACE = frozenset(" \t\r\n\f\v")
_DELIMITERS = frozenset("(),:")
_OPERATOR_CHARS = frozenset("+-*/%")
_DIGITS = frozenset(string.digits)
_IDENT_START = frozenset(string.ascii_letters + "_")
_WORD_CHARS = frozenset(string.ascii_letters + string.digits + "_.")

_DEC = r"[0-9](?:_?[0-9])*"
_NUMERAL_RE = re.compile(
    r"0[xX][0-9a-fA-F](?:_?[0-9a-fA-F])*"
    r"|0[oO][0-7](?:_?[0-7])*"
    r"|0[bB][01](?:_?[01])*"
    r"|(?:" + _DEC + r"(?:\.(?:" + _DEC + r")?)?|\." + _DEC + r")"
    r"(?:[eE][+-]?" + _DEC + r")?"
)
_MALFORMED_RE = re.compile(r"[A-Za-z0-9_.]*")
_WORD_RE = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")

_INCOMPLETE = "Incomplete expression"
_ADD_OPS = ("+", "-")
_MUL_OPS = ("*", "/", "//", "%")


def _read_numeral(s, start):
    """Read a numeral beginning at start. Returns (value, end_index)."""
    n = len(s)
    m = _NUMERAL_RE.match(s, start)
    if m is None:
        raise SyntaxError(f"'{s[start]}' is not a numeral")
    end = m.end()
    if end < n and s[end] in _WORD_CHARS:
        run_end = _MALFORMED_RE.match(s, start).end()
        raise SyntaxError(f"'{s[start:run_end]}' is not a numeral")
    text = m.group()
    clean = text.replace("_", "")
    lower = clean.lower()
    if lower.startswith(("0x", "0o", "0b")):
        value = int(clean, 0)
    elif any(ch in clean for ch in ".eE"):
        value = float(clean)
    else:
        value = int(clean)
    return value, end


def _prev_is_operand(tokens):
    """True if the last token ends an operand (so a following sign is binary)."""
    if not tokens:
        return False
    prev = tokens[-1]
    if isinstance(prev, (int, float)):
        return True
    if prev == ")":
        return True
    return isinstance(prev, str) and _WORD_RE.fullmatch(prev) is not None and prev != "lambda"


def tokenize(s):
    """Split source text into tokens.

    Numeral tokens are returned as Python int/float values; every other
    token (delimiters, operators, the keyword 'lambda', identifiers) is a str.
    """
    tokens = []
    i = 0
    n = len(s)
    while i < n:
        c = s[i]
        if c in _WHITESPACE:
            i += 1
        elif c in _DELIMITERS:
            tokens.append(c)
            i += 1
        elif (
            c in "+-"
            and i + 1 < n
            and (s[i + 1] in _DIGITS or (s[i + 1] == "." and i + 2 < n and s[i + 2] in _DIGITS))
            and not _prev_is_operand(tokens)
        ):
            value, end = _read_numeral(s, i + 1)
            tokens.append(-value if c == "-" else value)
            i = end
        elif c in _DIGITS or (c == "." and i + 1 < n and s[i + 1] in _DIGITS):
            value, end = _read_numeral(s, i)
            tokens.append(value)
            i = end
        elif s.startswith("//", i) or s.startswith("**", i):
            tokens.append(s[i:i + 2])
            i += 2
        elif c in _OPERATOR_CHARS:
            tokens.append(c)
            i += 1
        elif c in _IDENT_START:
            m = _WORD_RE.match(s, i)
            tokens.append(m.group())
            i = m.end()
        else:
            raise SyntaxError(f"'{c}' is not a token")
    return tokens


def next_token(src):
    """Consume and return the next token of the buffer.

    Raises SyntaxError if the buffer is exhausted.
    """
    if not src.has_more():
        raise SyntaxError(_INCOMPLETE)
    return src.pop()


def _peek(src):
    return src.current()


def _is_identifier(tok):
    return (
        isinstance(tok, str)
        and tok != "lambda"
        and _WORD_RE.fullmatch(tok) is not None
    )


def _unexpected(tok):
    return SyntaxError(f"Unexpected token '{tok}'")


def _parse_expr(src):
    """expr := term (('+' | '-') term)*"""
    left = _parse_term(src)
    while _peek(src) in _ADD_OPS:
        op = src.pop()
        right = _parse_term(src)
        left = CallExpr(Name(op), [left, right])
    return left


def _parse_term(src):
    """term := unary (('*' | '/' | '//' | '%') unary)*"""
    left = _parse_unary(src)
    while _peek(src) in _MUL_OPS:
        op = src.pop()
        right = _parse_unary(src)
        left = CallExpr(Name(op), [left, right])
    return left


def _parse_unary(src):
    """unary := ('+' | '-') unary | power"""
    if _peek(src) in ("+", "-"):
        op = src.pop()
        operand = _parse_unary(src)
        return CallExpr(Name(op), [operand])
    return _parse_power(src)


def _parse_power(src):
    """power := postfix ('**' unary)?"""
    base = _parse_postfix(src)
    if _peek(src) == "**":
        src.pop()
        exponent = _parse_unary(src)
        return CallExpr(Name("**"), [base, exponent])
    return base


def _parse_postfix(src):
    """postfix := primary ( '(' operands ')' )*"""
    expr = _parse_primary(src)
    while _peek(src) == "(":
        src.pop()
        operands = _parse_operands(src)
        expr = CallExpr(expr, operands)
    return expr


def _parse_primary(src):
    tok = next_token(src)
    if isinstance(tok, (int, float)):
        return Literal(tok)
    if tok == "(":
        expr = _parse_expr(src)
        closing = next_token(src)
        if closing != ")":
            raise _unexpected(closing)
        return expr
    if tok == "lambda":
        params = []
        if _peek(src) == ":":
            src.pop()
        else:
            while True:
                param = next_token(src)
                if not _is_identifier(param):
                    raise _unexpected(param)
                params.append(param)
                sep = next_token(src)
                if sep == ":":
                    break
                if sep != ",":
                    raise _unexpected(sep)
        body = _parse_expr(src)
        return LambdaExpr(params, body)
    if _is_identifier(tok):
        return Name(tok)
    raise _unexpected(tok)


def _parse_operands(src):
    """Parse call operands after the opening '(' has been consumed."""
    operands = []
    if _peek(src) == ")":
        src.pop()
        return operands
    while True:
        operands.append(_parse_expr(src))
        tok = next_token(src)
        if tok == ")":
            return operands
        if tok != ",":
            raise _unexpected(tok)


def read(s):
    """Tokenize the string and parse exactly one expression from it."""
    src = Buffer(tokenize(s))
    if not src.has_more():
        raise SyntaxError(_INCOMPLETE)
    expr = _parse_expr(src)
    if src.has_more():
        raise _unexpected(src.current())
    return expr
