"""Lexical analysis (tokenize) and syntax analysis (read) for PyCombinator."""

import re

from src.buffer import Buffer
from src.expr import Literal, Name, CallExpr, LambdaExpr

OPERATOR_CHARS = "+-*/%"
MULTI_CHAR_OPERATORS = ("**", "//")
OPERATOR_TOKENS = ("+", "-", "*", "/", "%", "**", "//")
DELIMITER_CHARS = "(),:"
DIGIT_CHARS = "0123456789"
KEYWORDS = ("lambda",)

_INT_PATTERN = re.compile(r"[0-9]+")
_FLOAT_PATTERN = re.compile(r"(?:[0-9]+\.[0-9]*|\.[0-9]+|[0-9]+)(?:[eE][+-]?[0-9]+)?")
_IDENT_PATTERN = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")


# ---------------------------------------------------------------------------
# Lexical analysis
# ---------------------------------------------------------------------------

def _is_digit(ch):
    return ch is not None and ch in DIGIT_CHARS


def _starts_numeral(src, offset):
    ch = src.peek(offset)
    return _is_digit(ch) or (ch == "." and _is_digit(src.peek(offset + 1)))


def _is_ident_start(ch):
    return ch is not None and (ch == "_" or (ch.isascii() and ch.isalpha()))


def _is_ident_part(ch):
    return ch is not None and (ch == "_" or (ch.isascii() and ch.isalnum()))


def _raise_lex_error(message, src):
    error = SyntaxError(message)
    error.offset = src.index + 1
    raise error


def _scan_numeral_text(src):
    """Consume the characters that make up a numeral-like lexeme."""
    chars = []
    while True:
        ch = src.current()
        if ch is None:
            break
        if ch.isascii() and (ch.isalnum() or ch == "."):
            chars.append(src.pop())
        elif ch in "+-" and chars and chars[-1] in "eE":
            # Exponent sign, e.g. 1e-5
            chars.append(src.pop())
        else:
            break
    return "".join(chars)


def _numeral_value(text, src, start):
    if _INT_PATTERN.fullmatch(text):
        return int(text)
    if _FLOAT_PATTERN.fullmatch(text):
        return float(text)
    error = SyntaxError(f"'{text}' is not a numeral")
    error.offset = start + 1
    raise error


def next_token(src):
    """Read the next token from a character Buffer.

    Whitespace is skipped. Numerals (including negative ones such as -3)
    are returned as Python numbers, every other token as a str.
    Returns None when the input is exhausted.
    """
    while src.current() is not None and src.current().isspace():
        src.pop()
    ch = src.current()
    if ch is None:
        return None

    negative = False
    if ch == "-" and _starts_numeral(src, 1):
        src.pop()
        negative = True

    if _starts_numeral(src, 0):
        start = src.index
        text = _scan_numeral_text(src)
        value = _numeral_value(text, src, start)
        return -value if negative else value

    if negative:
        # Unreachable in practice, kept for safety
        return "-"

    if _is_ident_start(ch):
        chars = []
        while _is_ident_part(src.current()):
            chars.append(src.pop())
        return "".join(chars)

    two = ch + (src.peek(1) or "")
    if two in MULTI_CHAR_OPERATORS:
        src.pop()
        src.pop()
        return two

    if ch in DELIMITER_CHARS or ch in OPERATOR_CHARS:
        return src.pop()

    _raise_lex_error(f"'{ch}' is not a token", src)


def tokenize(s):
    """Convert a string into a list of tokens."""
    src = Buffer(s)
    tokens = []
    while True:
        token = next_token(src)
        if token is None:
            break
        tokens.append(token)
    return tokens


# ---------------------------------------------------------------------------
# Syntax analysis
#
# expr      := 'lambda' [IDENT (',' IDENT)*] ':' expr | call
# call      := primary ('(' [expr (',' expr)*] ')')*
# primary   := NUMBER | '-' NUMBER | NAME | '(' expr ')'
# ---------------------------------------------------------------------------

def _is_number(tok):
    return isinstance(tok, (int, float)) and not isinstance(tok, bool)


def _is_identifier(tok):
    return (isinstance(tok, str) and tok not in KEYWORDS
            and _IDENT_PATTERN.fullmatch(tok) is not None)


def _is_name(tok):
    if not isinstance(tok, str):
        return False
    return tok in OPERATOR_TOKENS or _is_identifier(tok)


def _peek_required(buf):
    tok = buf.current()
    if tok is None:
        raise SyntaxError("Incomplete expression")
    return tok


def _expect(buf, expected):
    tok = _peek_required(buf)
    if tok != expected:
        raise SyntaxError(f"Unexpected token '{tok}', expected '{expected}'")
    buf.pop()
    return tok


def _parse_expr(buf):
    tok = _peek_required(buf)
    if tok == "lambda":
        return _parse_lambda(buf)
    return _parse_call(buf)


def _parse_lambda(buf):
    buf.pop()  # 'lambda'
    parameters = []
    if _peek_required(buf) != ":":
        while True:
            tok = _peek_required(buf)
            if not _is_identifier(tok):
                raise SyntaxError(f"Unexpected token '{tok}' in parameter list")
            buf.pop()
            parameters.append(tok)
            if _peek_required(buf) == ",":
                buf.pop()
                continue
            break
    _expect(buf, ":")
    body = _parse_expr(buf)
    return LambdaExpr(parameters, body)


def _parse_call(buf):
    expr = _parse_primary(buf)
    while buf.current() == "(":
        buf.pop()
        operands = []
        if _peek_required(buf) != ")":
            while True:
                operands.append(_parse_expr(buf))
                if _peek_required(buf) == ",":
                    buf.pop()
                    continue
                break
        _expect(buf, ")")
        expr = CallExpr(expr, operands)
    return expr


def _parse_primary(buf):
    tok = _peek_required(buf)
    if _is_number(tok):
        buf.pop()
        return Literal(tok)
    if tok == "-" and _is_number(buf.peek(1)):
        buf.pop()
        number = buf.pop()
        return Literal(-number)
    if tok == "(":
        buf.pop()
        expr = _parse_expr(buf)
        _expect(buf, ")")
        return expr
    if _is_name(tok):
        buf.pop()
        return Name(tok)
    raise SyntaxError(f"Unexpected token '{tok}'")


def read(s):
    """Tokenize the string and parse exactly one expression from it."""
    buf = Buffer(tokenize(s))
    if buf.current() is None:
        raise SyntaxError("Incomplete expression")
    expr = _parse_expr(buf)
    if buf.current() is not None:
        raise SyntaxError(f"Unexpected token '{buf.current()}' after expression")
    return expr
