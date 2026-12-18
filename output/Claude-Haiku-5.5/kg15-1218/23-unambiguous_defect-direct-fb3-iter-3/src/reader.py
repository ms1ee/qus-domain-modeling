"""Lexical and syntactic analysis for PyCombinator.

Grammar (informal):

    expr        := binary
    binary      := unary ( BINOP binary )*           (precedence climbing)
    unary       := OP '(' [ expr ( ',' expr )* ] ')'   (operator used as a call)
                 | '-' binary(power level) | '+' binary(power level) | primary
    primary     := atom ( '(' [ expr ( ',' expr )* ] ')' )*
    atom        := NUMBER | NAME | '(' expr ')' | lambda_expr
    lambda_expr := 'lambda' [ NAME ( ',' NAME )* ] ':' expr
"""

import re
import string

from src.buffer import Buffer
from src.expr import Literal, Name, CallExpr, LambdaExpr

DELIMITERS = ("(", ")", ",", ":")
OPERATORS = ("+", "-", "*", "/", "//", "%", "**")
KEYWORDS = ("lambda",)

BINARY_PRECEDENCE = {
    "+": 1,
    "-": 1,
    "*": 2,
    "/": 2,
    "//": 2,
    "%": 2,
    "**": 4,
}
POWER_PRECEDENCE = 4

_DIGITS_CHARS = string.digits
_NUMERAL_START = string.digits + "."
_NUMERAL_CHARS = string.ascii_letters + string.digits + "._"
_IDENT_START = string.ascii_letters + "_"
_IDENT_CHARS = string.ascii_letters + string.digits + "_"

# Tokens after which a '+' or '-' directly before a number starts a signed numeral.
_SIGN_AFTER = ("(", ",", ":") + OPERATORS

_D = r"[0-9](?:_?[0-9])*"
_INT_RE = re.compile(r"[+-]?" + _D)
_PREFIXED_INT_RE = re.compile(
    r"[+-]?0(?:[xX](?:_?[0-9a-fA-F])+|[oO](?:_?[0-7])+|[bB](?:_?[01])+)"
)
_FLOAT_RE = re.compile(
    r"[+-]?(?:" + _D + r"\.(?:" + _D + r")?|\." + _D + r"|" + _D + r")(?:[eE][+-]?" + _D + r")?"
)


def _parse_numeral(text):
    """Convert numeral text into an int or float, or raise SyntaxError."""
    clean = text.replace("_", "")
    if _INT_RE.fullmatch(text):
        return int(clean, 10)
    if _PREFIXED_INT_RE.fullmatch(text):
        return int(clean, 0)
    if _FLOAT_RE.fullmatch(text):
        return float(clean)
    raise SyntaxError(f"'{text}' is not a numeral")


def _numeral_end(s, i):
    """Return the index just past the numeral-like run that starts at position i."""
    n = len(s)
    j = i
    if s[j] in "+-":
        j += 1
    is_hex = s[j:j + 2].lower() == "0x"
    while j < n:
        ch = s[j]
        if ch in _NUMERAL_CHARS:
            j += 1
        elif ch in "+-" and not is_hex and s[j - 1] in "eE":
            j += 1
        else:
            break
    return j


def _sign_allowed(tokens):
    if not tokens:
        return True
    last = tokens[-1]
    return isinstance(last, str) and last in _SIGN_AFTER


def tokenize(s):
    """Split a string into tokens.

    Numeral tokens are returned as Python numbers, every other token as str.
    Whitespace is skipped. A '+' or '-' directly before a number is part of the
    numeral only where a value cannot precede it; otherwise it is an operator.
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
        elif (
            c in "+-"
            and i + 1 < n
            and (
                s[i + 1] in _DIGITS_CHARS
                or (s[i + 1] == "." and i + 2 < n and s[i + 2] in _DIGITS_CHARS)
            )
            and _sign_allowed(tokens)
        ):
            j = _numeral_end(s, i)
            tokens.append(_parse_numeral(s[i:j]))
            i = j
        elif c in _NUMERAL_START:
            j = _numeral_end(s, i)
            tokens.append(_parse_numeral(s[i:j]))
            i = j
        elif c == "*":
            if i + 1 < n and s[i + 1] == "*":
                tokens.append("**")
                i += 2
            else:
                tokens.append("*")
                i += 1
        elif c == "/":
            if i + 1 < n and s[i + 1] == "/":
                tokens.append("//")
                i += 2
            else:
                tokens.append("/")
                i += 1
        elif c in "+-%":
            tokens.append(c)
            i += 1
        elif c in _IDENT_START:
            j = i + 1
            while j < n and s[j] in _IDENT_CHARS:
                j += 1
            tokens.append(s[i:j])
            i = j
        else:
            raise SyntaxError(f"'{c}' is not a token")
    return tokens


def next_token(src: Buffer):
    """Consume and return the next token from src.

    Raises SyntaxError("Incomplete expression") if no tokens remain.
    """
    if not src.has_more():
        raise SyntaxError("Incomplete expression")
    return src.pop()


def _is_identifier(token):
    return (
        isinstance(token, str)
        and token not in DELIMITERS
        and token not in OPERATORS
        and token not in KEYWORDS
    )


def _unexpected(token):
    return SyntaxError(f"Unexpected token '{token}'")


def _read_atom(src):
    token = next_token(src)
    if isinstance(token, (int, float)):
        return Literal(token)
    if token == "lambda":
        return _read_lambda(src)
    if token == "(":
        expr = read_expr(src)
        close = next_token(src)
        if close != ")":
            raise _unexpected(close)
        return expr
    if _is_identifier(token):
        return Name(token)
    raise _unexpected(token)


def _read_operands(src):
    """Read call operands after '(' has been consumed, through the closing ')'."""
    operands = []
    if src.current() == ")":
        src.pop()
        return operands
    while True:
        operands.append(read_expr(src))
        token = next_token(src)
        if token == ")":
            return operands
        if token != ",":
            raise _unexpected(token)


def _read_lambda(src):
    """Read a lambda expression after the 'lambda' keyword has been consumed."""
    parameters = []
    if src.current() != ":":
        while True:
            token = next_token(src)
            if not _is_identifier(token):
                raise _unexpected(token)
            if token in parameters:
                raise SyntaxError(f"Duplicate parameter '{token}'")
            parameters.append(token)
            if src.current() == ",":
                src.pop()
                continue
            break
    colon = next_token(src)
    if colon != ":":
        raise _unexpected(colon)
    body = read_expr(src)
    return LambdaExpr(parameters, body)


def _read_primary(src: Buffer):
    """Parse an atom followed by any number of call suffixes."""
    expr = _read_atom(src)
    while src.current() == "(":
        src.pop()
        expr = CallExpr(expr, _read_operands(src))
    return expr


def _read_unary(src: Buffer):
    token = src.current()
    if isinstance(token, str) and token in OPERATORS and src.peek() == "(":
        # An operator written in call form, e.g. +(1, 2) or -(5, 3).
        src.pop()
        src.pop()  # '('
        operands = _read_operands(src)
        if token == "-" and len(operands) == 1:
            expr = CallExpr(Name("neg"), operands)
        elif token == "+" and len(operands) == 1:
            expr = operands[0]
        else:
            expr = CallExpr(Name(token), operands)
        while src.current() == "(":
            src.pop()
            expr = CallExpr(expr, _read_operands(src))
        return expr
    if token == "-":
        src.pop()
        operand = _read_binary(src, POWER_PRECEDENCE)
        if isinstance(operand, Literal):
            return Literal(-operand.value)
        return CallExpr(Name("neg"), [operand])
    if token == "+":
        src.pop()
        return _read_binary(src, POWER_PRECEDENCE)
    return _read_primary(src)


def _read_binary(src: Buffer, min_prec):
    left = _read_unary(src)
    while True:
        op = src.current()
        if not isinstance(op, str) or op not in BINARY_PRECEDENCE:
            break
        prec = BINARY_PRECEDENCE[op]
        if prec < min_prec:
            break
        src.pop()
        next_min = prec if op == "**" else prec + 1
        right = _read_binary(src, next_min)
        left = CallExpr(Name(op), [left, right])
    return left


def read_expr(src: Buffer):
    """Parse one expression from the buffer, consuming its tokens."""
    return _read_binary(src, 0)


def read(s: str):
    """Tokenize the string and parse exactly one expression from it."""
    buf = Buffer(tokenize(s))
    expr = read_expr(buf)
    if buf.has_more():
        raise _unexpected(buf.current())
    return expr
