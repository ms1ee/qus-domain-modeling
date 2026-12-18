"""Lexical analysis (tokenize) and syntax analysis (parse) for PyCombinator."""

import string

from src.buffer import Buffer
from src.expr import Literal, Name, CallExpr, LambdaExpr

DELIMITERS = ("(", ")", ",", ":")
KEYWORDS = ("lambda",)
OPERATORS = ("**", "//", "+", "-", "*", "/", "%")

_ADD_OPS = ("+", "-")
_MUL_OPS = ("*", "/", "//", "%")

_DIGITS = set(string.digits)
_NAME_START = set(string.ascii_letters + "_")
_NAME_CHARS = set(string.ascii_letters + string.digits + "_")
_OPERATOR_CHARS = set("+-*/%")
_SIGN_CHARS = ("+", "-")
# A sign directly before a numeral is part of the numeral when the previous
# token cannot end a value (i.e. it is a delimiter, an operator, or nothing).
_SIGN_PREFIX_DELIMITERS = ("(", ",", ":")


def _parse_numeral(text):
    """Convert numeral text to an int or float, or raise SyntaxError.

    Supports decimal integers, hexadecimal/octal/binary integers with
    0x/0o/0b prefixes, and floating-point numbers (including exponents).
    """
    try:
        return int(text, 10)
    except ValueError:
        pass
    try:
        return int(text, 0)
    except ValueError:
        pass
    try:
        return float(text)
    except ValueError:
        raise SyntaxError(f"'{text}' is not a numeral")


def _starts_numeral(s, i):
    """Return True if a numeral (digit or .digit) starts at index i."""
    n = len(s)
    if i >= n:
        return False
    if s[i] in _DIGITS:
        return True
    return s[i] == "." and i + 1 < n and s[i + 1] in _DIGITS


def _sign_allowed(tokens):
    """Return True if a sign at this point may start a signed numeral."""
    if not tokens:
        return True
    prev = tokens[-1]
    if not isinstance(prev, str):
        return False
    return prev in _SIGN_PREFIX_DELIMITERS or prev in OPERATORS


def tokenize(s):
    """Split the string into tokens.

    Numerals become Python numbers; every other token is a str.
    Operator symbols become name tokens. Whitespace is skipped.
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
            c in _SIGN_CHARS
            and i + 1 < n
            and _starts_numeral(s, i + 1)
            and _sign_allowed(tokens)
        )
        if signed or _starts_numeral(s, i):
            start = i
            j = i + 1 if signed else i
            j = j + 1
            while j < n:
                ch = s[j]
                if ch in _NAME_CHARS or ch == ".":
                    j += 1
                elif ch in _SIGN_CHARS and s[j - 1] in "eE":
                    j += 1
                else:
                    break
            tokens.append(_parse_numeral(s[start:j]))
            i = j
        elif c in _NAME_START:
            j = i + 1
            while j < n and s[j] in _NAME_CHARS:
                j += 1
            tokens.append(s[i:j])
            i = j
        elif s[i:i + 2] in ("**", "//"):
            tokens.append(s[i:i + 2])
            i += 2
        elif c in _OPERATOR_CHARS:
            tokens.append(c)
            i += 1
        else:
            raise SyntaxError(f"'{c}' is not a token")
    return tokens


def next_token(src: Buffer):
    """Consume and return the next token from the buffer."""
    return src.pop()


def _is_name(tok):
    return (
        isinstance(tok, str)
        and len(tok) > 0
        and tok[0] in _NAME_START
        and tok not in KEYWORDS
        and tok not in DELIMITERS
    )


def _current_in(src, options):
    """Return True if the next token is a string contained in options."""
    tok = src.current()
    return isinstance(tok, str) and tok in options


def _read_expr(src):
    """Parse an expression with infix operators (lowest precedence: + and -)."""
    left = _read_term(src)
    while _current_in(src, _ADD_OPS):
        op = next_token(src)
        right = _read_term(src)
        left = CallExpr(Name(op), [left, right])
    return left


def _read_term(src):
    """Parse multiplicative operators (*, /, //, %)."""
    left = _read_unary(src)
    while _current_in(src, _MUL_OPS):
        op = next_token(src)
        right = _read_unary(src)
        left = CallExpr(Name(op), [left, right])
    return left


def _read_unary(src):
    """Parse prefix + and - (also supports prefix calls such as -(1, 2))."""
    if _current_in(src, _ADD_OPS):
        op = next_token(src)
        if src.has_more() and src.current() == "(":
            next_token(src)
            return CallExpr(Name(op), _read_operands(src))
        operand = _read_unary(src)
        return CallExpr(Name(op), [operand])
    return _read_power(src)


def _read_power(src):
    """Parse the exponent operator ** (right-associative)."""
    base = _read_postfix(src)
    if _current_in(src, ("**",)):
        next_token(src)
        exponent = _read_unary(src)
        return CallExpr(Name("**"), [base, exponent])
    return base


def _read_postfix(src):
    """Parse an atom followed by any number of call suffixes."""
    expr = _read_atom(next_token(src), src)
    while src.has_more() and src.current() == "(":
        next_token(src)
        expr = CallExpr(expr, _read_operands(src))
    return expr


def _read_atom(tok, src):
    if isinstance(tok, str):
        if tok == "(":
            inner = _read_expr(src)
            closing = next_token(src)
            if closing != ")":
                raise SyntaxError(f"Expected ')' but found '{closing}'")
            return inner
        if tok == "lambda":
            return _read_lambda(src)
        if tok in DELIMITERS:
            raise SyntaxError(f"Unexpected '{tok}'")
        return Name(tok)
    return Literal(tok)


def _read_operands(src):
    """Read call operands after '(' up to and including ')'."""
    operands = []
    if src.has_more() and src.current() == ")":
        next_token(src)
        return operands
    while True:
        operands.append(_read_expr(src))
        tok = next_token(src)
        if tok == ")":
            return operands
        if tok != ",":
            raise SyntaxError(f"Expected ',' or ')' but found '{tok}'")


def _read_lambda(src):
    params = []
    if src.has_more() and src.current() == ":":
        next_token(src)
    else:
        while True:
            tok = next_token(src)
            if not _is_name(tok):
                raise SyntaxError(f"'{tok}' is not a valid parameter name")
            params.append(tok)
            tok = next_token(src)
            if tok == ":":
                break
            if tok != ",":
                raise SyntaxError(f"Expected ',' or ':' but found '{tok}'")
    body = _read_expr(src)
    return LambdaExpr(params, body)


def read(s: str):
    """Tokenize the string and parse exactly one expression from it."""
    src = Buffer(tokenize(s))
    if not src.has_more():
        raise SyntaxError("Incomplete expression")
    expr = _read_expr(src)
    if src.has_more():
        raise SyntaxError(f"Unexpected '{src.current()}' after expression")
    return expr
