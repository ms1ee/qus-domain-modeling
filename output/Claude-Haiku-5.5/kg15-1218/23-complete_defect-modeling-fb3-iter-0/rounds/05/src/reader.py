"""Lexical and syntactic analysis for PyCombinator.

tokenize() converts a string into a list of tokens. Numeral tokens are
Python numbers; every other token is a str.

read() tokenizes a string and parses exactly one expression from it.
"""
import re

from src.buffer import Buffer
from src.expr import Literal, Name, CallExpr, LambdaExpr

DELIMITERS = ("(", ")", ",", ":")
KEYWORDS = ("lambda",)

# A numeral: optional sign, integer or decimal part, optional exponent.
_NUMERAL_RE = re.compile(
    r"[+-]?(?:[0-9]+\.?[0-9]*|\.[0-9]+)(?:[eE][+-]?[0-9]+)?")


def _is_digit(ch):
    return "0" <= ch <= "9"


def _is_letter(ch):
    return ("a" <= ch <= "z") or ("A" <= ch <= "Z")


def _is_word_char(ch):
    return _is_digit(ch) or _is_letter(ch) or ch == "_"


def _starts_numeral(s, i):
    """Return True if a numeral begins at position i of s (sign excluded check)."""
    n = len(s)
    j = i
    if s[j] in "+-":
        j += 1
    if j >= n:
        return False
    return _is_digit(s[j]) or (s[j] == "." and j + 1 < n and _is_digit(s[j + 1]))


def _sign_allowed(tokens):
    """A sign may begin a numeral only where an operand cannot precede it."""
    if not tokens:
        return True
    last = tokens[-1]
    return isinstance(last, str) and (last in DELIMITERS or last in KEYWORDS)


def _not_a_token(token):
    return SyntaxError(f"'{token}' is not a token")


def tokenize(s):
    """Convert a source string into a list of tokens.

    Numerals become int or float (signed numerals are allowed where a
    sign cannot be a binary operator); all other tokens remain str.
    Raises SyntaxError for characters that are not tokens and for
    malformed numerals.
    """
    tokens = []
    i = 0
    n = len(s)
    while i < n:
        ch = s[i]
        if ch.isspace():
            i += 1
        elif ch in DELIMITERS:
            tokens.append(ch)
            i += 1
        elif ch in "+-" and (not _starts_numeral(s, i) or not _sign_allowed(tokens)):
            raise _not_a_token(ch)
        elif _starts_numeral(s, i):
            match = _NUMERAL_RE.match(s, i)
            end = match.end()
            if end < n and (_is_word_char(s[end]) or s[end] == "."):
                j = end
                while j < n and (_is_word_char(s[j]) or s[j] == "."):
                    j += 1
                raise SyntaxError(f"'{s[i:j]}' is not a numeral")
            text = match.group()
            if any(c in text for c in ".eE"):
                tokens.append(float(text))
            else:
                tokens.append(int(text))
            i = end
        elif _is_letter(ch) or ch == "_":
            j = i
            while j < n and _is_word_char(s[j]):
                j += 1
            tokens.append(s[i:j])
            i = j
        else:
            raise _not_a_token(ch)
    return tokens


def next_token(src):
    """Consume and return the next token from the Buffer src.

    Raises SyntaxError("Incomplete expression") if no tokens remain.
    """
    return src.pop()


def _is_numeral(token):
    return isinstance(token, (int, float)) and not isinstance(token, bool)


def _is_name(token):
    return (isinstance(token, str)
            and token not in DELIMITERS
            and token not in KEYWORDS)


def _expect(src, expected):
    token = next_token(src)
    if token != expected:
        raise _not_a_token(token)


def _read_operands(src):
    """Read call operands after an opening parenthesis has been consumed."""
    operands = []
    if src.current() == ")":
        next_token(src)
        return operands
    while True:
        operands.append(read_expr(src))
        token = next_token(src)
        if token == ")":
            return operands
        if token != ",":
            raise _not_a_token(token)


def _read_lambda(src):
    """Read a lambda expression after the 'lambda' keyword has been consumed."""
    params = []
    token = next_token(src)
    if token != ":":
        while True:
            if not _is_name(token) or token in params:
                raise _not_a_token(token)
            params.append(token)
            token = next_token(src)
            if token == ":":
                break
            if token != ",":
                raise _not_a_token(token)
            token = next_token(src)
    body = read_expr(src)
    return LambdaExpr(params, body)


def read_expr(src):
    """Parse one expression from the Buffer src."""
    token = next_token(src)
    if _is_numeral(token):
        expr = Literal(token)
    elif token == "(":
        expr = read_expr(src)
        _expect(src, ")")
    elif token == "lambda":
        return _read_lambda(src)
    elif _is_name(token):
        expr = Name(token)
    else:
        raise _not_a_token(token)

    # Postfix call expressions: primary(args...)(args...)...
    while src.current() == "(":
        next_token(src)
        operands = _read_operands(src)
        expr = CallExpr(expr, operands)
    return expr


def read(s):
    """Tokenize the string s and parse exactly one expression from it."""
    src = Buffer(tokenize(s))
    if not src.more():
        raise SyntaxError("Incomplete expression")
    expr = read_expr(src)
    if src.more():
        raise _not_a_token(src.current())
    return expr
