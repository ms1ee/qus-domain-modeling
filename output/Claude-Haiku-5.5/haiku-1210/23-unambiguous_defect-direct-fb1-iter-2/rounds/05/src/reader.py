"""Lexical analysis and syntax analysis for PyCombinator."""

import string

from src.buffer import Buffer
from src.expr import CallExpr, LambdaExpr, Literal, Name

DELIMITERS = ("(", ")", ",", ":")
KEYWORDS = ("lambda",)

_ASCII_DIGITS = "0123456789"
_ASCII_LETTERS = string.ascii_letters
_LETTER_START = _ASCII_LETTERS + "_"
_WORD_CHARS = _ASCII_LETTERS + _ASCII_DIGITS + "_"
_NUMERAL_CHARS = _ASCII_LETTERS + _ASCII_DIGITS + "_"
_SIGN_PREFIX_TOKENS = ("(", ",", ":")


def _is_letter_start(c):
    return c in _LETTER_START


def _is_word_char(c):
    return c in _WORD_CHARS


def _is_digit(c):
    return c in _ASCII_DIGITS


def _starts_numeral(s, k):
    """True if a numeral body (digit, or '.' followed by digit) starts at k."""
    if k >= len(s):
        return False
    if _is_digit(s[k]):
        return True
    return s[k] == "." and k + 1 < len(s) and _is_digit(s[k + 1])


def _to_numeral(text):
    """Convert numeral text into an int or float, or raise SyntaxError."""
    try:
        return int(text)
    except ValueError:
        pass
    try:
        return float(text)
    except ValueError:
        raise SyntaxError(f"'{text}' is not a numeral")


def _sign_allowed(tokens):
    """A sign may prefix a numeral only where an operand can begin."""
    if not tokens:
        return True
    prev = tokens[-1]
    return isinstance(prev, str) and prev in _SIGN_PREFIX_TOKENS


def tokenize(s):
    """Split the string into tokens.

    Numeral tokens are returned as Python numbers; every other token is
    returned as a str (delimiters, the keyword 'lambda', or identifiers).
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
        if _is_letter_start(c):
            j = i + 1
            while j < n and _is_word_char(s[j]):
                j += 1
            tokens.append(s[i:j])
            i = j
            continue
        # A numeral may start with a sign directly followed by its body,
        # but only where an operand can begin.
        if c in "+-":
            body = i + 1
            if not _sign_allowed(tokens):
                raise SyntaxError(f"'{c}' is not a token")
        else:
            body = i
        if _starts_numeral(s, body):
            start = i
            j = body + 1
            while j < n:
                ch = s[j]
                if ch in _NUMERAL_CHARS or ch == ".":
                    j += 1
                elif ch in "+-" and s[j - 1] in "eE":
                    j += 1
                else:
                    break
            tokens.append(_to_numeral(s[start:j]))
            i = j
            continue
        raise SyntaxError(f"'{c}' is not a token")
    return tokens


def next_token(src: Buffer):
    """Consume and return the next token of the buffer."""
    if src.current() is None:
        raise SyntaxError("Incomplete expression")
    return src.pop()


def _is_number(tok):
    return isinstance(tok, (int, float)) and not isinstance(tok, bool)


def _is_identifier(tok):
    return (
        isinstance(tok, str)
        and tok not in DELIMITERS
        and tok not in KEYWORDS
        and len(tok) > 0
        and _is_letter_start(tok[0])
    )


def _expect(src, delimiter):
    tok = next_token(src)
    if tok != delimiter:
        raise SyntaxError(f"Unexpected token '{tok}', expected '{delimiter}'")


def _parse_lambda(src):
    """Parse the parameter list and body after the 'lambda' keyword."""
    parameters = []
    tok = next_token(src)
    if tok == ":":
        return LambdaExpr(parameters, _parse_expr(src))
    while True:
        if not _is_identifier(tok):
            raise SyntaxError(f"Unexpected token '{tok}' in lambda parameters")
        parameters.append(tok)
        tok = next_token(src)
        if tok == ":":
            break
        if tok != ",":
            raise SyntaxError(f"Unexpected token '{tok}' in lambda parameters")
        tok = next_token(src)
    body = _parse_expr(src)
    return LambdaExpr(parameters, body)


def _parse_operands(src):
    """Parse call operands after '('; consumes the closing ')'."""
    operands = []
    if src.current() == ")":
        src.pop()
        return operands
    while True:
        operands.append(_parse_expr(src))
        tok = next_token(src)
        if tok == ")":
            return operands
        if tok != ",":
            raise SyntaxError(f"Unexpected token '{tok}' in call arguments")


def _parse_expr(src):
    tok = next_token(src)
    if tok == "lambda":
        expr = _parse_lambda(src)
    elif _is_number(tok):
        expr = Literal(tok)
    elif _is_identifier(tok):
        expr = Name(tok)
    elif tok == "(":
        expr = _parse_expr(src)
        _expect(src, ")")
    else:
        raise SyntaxError(f"Unexpected token '{tok}'")

    while src.current() == "(":
        src.pop()
        operands = _parse_operands(src)
        expr = CallExpr(expr, operands)
    return expr


def read(s: str):
    """Tokenize the string and parse one expression from it.

    Tokens after the first complete expression are ignored.
    """
    src = Buffer(tokenize(s))
    return _parse_expr(src)
