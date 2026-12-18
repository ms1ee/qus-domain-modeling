"""Lexical analysis (tokenize) and syntax analysis (read) for PyCombinator."""

import string

from src.buffer import Buffer
from src.expr import Literal, Name, CallExpr, LambdaExpr

WHITESPACE = (" ", "\t", "\n", "\r")
DELIMITERS = ("(", ")", ",", ":")
KEYWORDS = ("lambda",)
DIGITS = "0123456789"
NAME_START = string.ascii_letters + "_"
NAME_CHARS = NAME_START + DIGITS
NUMERAL_CHARS = DIGITS + string.ascii_letters + "."
SIGN_CHARS = ("+", "-")
INCOMPLETE = "Incomplete expression"


def _in(char, chars):
    """Membership test that tolerates None (end of input)."""
    return char is not None and char in chars


def _lex_error(message, index):
    """Create a SyntaxError that records the 0-based character index of the problem.

    The message text is exactly `message`; the location is stored in `offset`
    (1-based, as in Python's own SyntaxError) and `lineno`.
    """
    error = SyntaxError(message)
    error.offset = index + 1
    error.lineno = 1
    return error


def _starts_numeral(src):
    """Return True if the cursor begins a numeral (digit, or dot followed by digit)."""
    char = src.current()
    if _in(char, DIGITS):
        return True
    return char == "." and _in(src.peek(1), DIGITS)


def next_token(src):
    """Consume characters from `src` (a Buffer of characters) and return the next token.

    Whitespace is skipped. Returns None when the input is exhausted.
    Numerals are returned as Python int/float (optionally signed), every other token as str.
    """
    while src.has_more() and src.current() in WHITESPACE:
        src.pop()
    if not src.has_more():
        return None

    char = src.current()
    start = src.index

    if char in DELIMITERS:
        return src.pop()

    if _starts_numeral(src):
        return _read_numeral(src)

    if _in(char, SIGN_CHARS):
        nxt = src.peek(1)
        after = src.peek(2)
        if _in(nxt, DIGITS) or (nxt == "." and _in(after, DIGITS)):
            sign = src.pop()
            number = _read_numeral(src)
            return -number if sign == "-" else number

    if _in(char, NAME_START):
        chars = []
        while _in(src.current(), NAME_CHARS):
            chars.append(src.pop())
        return "".join(chars)

    raise _lex_error(f"'{char}' is not a token", start)


def _read_numeral(src):
    """Read a numeral starting at the cursor and convert it to a Python number."""
    start = src.index
    chars = []
    while _in(src.current(), NUMERAL_CHARS):
        chars.append(src.pop())
    text = "".join(chars)
    if text.isdigit():
        return int(text)
    try:
        return float(text)
    except ValueError:
        raise _lex_error(f"'{text}' is not a numeral", start) from None


def tokenize(s):
    """Convert a source string into a list of tokens."""
    src = Buffer(s)
    tokens = []
    while True:
        token = next_token(src)
        if token is None:
            break
        tokens.append(token)
    return tokens


def _is_identifier(token):
    return (
        isinstance(token, str)
        and token not in DELIMITERS
        and token not in KEYWORDS
    )


def _expect_name(src):
    """Consume a parameter name from the token buffer."""
    if not src.has_more():
        raise SyntaxError(INCOMPLETE)
    token = src.pop()
    if not _is_identifier(token):
        raise SyntaxError(f"'{token}' is not a valid parameter name")
    return token


def _expect_delimiter(src, delimiter):
    """Consume the given delimiter token or raise a SyntaxError."""
    if not src.has_more():
        raise SyntaxError(INCOMPLETE)
    token = src.pop()
    if token != delimiter:
        raise SyntaxError(f"Expected '{delimiter}' but found '{token}'")


def _read_arguments(src):
    """Parse call arguments after an opening parenthesis has been consumed."""
    operands = []
    if src.has_more() and src.current() == ")":
        src.pop()
        return operands
    while True:
        operands.append(_read_expr(src))
        if not src.has_more():
            raise SyntaxError(INCOMPLETE)
        token = src.pop()
        if token == ")":
            return operands
        if token == ",":
            continue
        raise SyntaxError(f"Expected ',' or ')' but found '{token}'")


def _read_lambda(src):
    """Parse a lambda expression after the 'lambda' keyword has been consumed."""
    parameters = []
    if src.has_more() and src.current() != ":":
        while True:
            parameters.append(_expect_name(src))
            if src.has_more() and src.current() == ",":
                src.pop()
                continue
            break
    _expect_delimiter(src, ":")
    body = _read_expr(src)
    return LambdaExpr(parameters, body)


def _read_primary(src):
    """Parse a literal, name, parenthesized expression, or lambda expression."""
    if not src.has_more():
        raise SyntaxError(INCOMPLETE)
    token = src.pop()

    if isinstance(token, (int, float)):
        return Literal(token)

    if token == "(":
        expr = _read_expr(src)
        _expect_delimiter(src, ")")
        return expr

    if token == "lambda":
        return _read_lambda(src)

    if _is_identifier(token):
        return Name(token)

    raise SyntaxError(f"Unexpected token '{token}'")


def _read_expr(src):
    """Parse an expression, including any trailing call suffixes."""
    expr = _read_primary(src)
    while src.has_more() and src.current() == "(":
        src.pop()
        operands = _read_arguments(src)
        expr = CallExpr(expr, operands)
    return expr


def read(s):
    """Tokenize the string `s` and parse exactly one expression from it."""
    src = Buffer(tokenize(s))
    if not src.has_more():
        raise SyntaxError(INCOMPLETE)
    expr = _read_expr(src)
    if src.has_more():
        raise SyntaxError(f"Unexpected token '{src.current()}' after expression")
    return expr
