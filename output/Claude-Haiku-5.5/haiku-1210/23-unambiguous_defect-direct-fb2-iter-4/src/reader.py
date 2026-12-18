"""Lexical analysis (tokenize) and syntax analysis (parse) for PyCombinator."""

from src.buffer import Buffer
from src.expr import Literal, Name, CallExpr, LambdaExpr

WHITESPACE = " \t\r\n\f\v"
DELIMITERS = ("(", ")", ",", ":")
ADD_OPS = ("+", "-")
MUL_OPS = ("*", "/", "//", "%")
POWER_OP = "**"
OPERATOR_TOKENS = ADD_OPS + MUL_OPS + (POWER_OP,)
KEYWORD_LAMBDA = "lambda"
INCOMPLETE = "Incomplete expression"


# ---------------------------------------------------------------------------
# Errors
# ---------------------------------------------------------------------------

def _syntax_error(message, position=None):
    """Build a SyntaxError carrying an optional source position."""
    error = SyntaxError(message)
    error.position = position
    return error


def _incomplete():
    return _syntax_error(INCOMPLETE)


def _unexpected(token):
    return _syntax_error(f"Unexpected token '{token}'")


# ---------------------------------------------------------------------------
# Lexer
# ---------------------------------------------------------------------------

def _is_digit(ch):
    return ch is not None and "0" <= ch <= "9"


def _skip_whitespace(src):
    while src.current() is not None and src.current() in WHITESPACE:
        src.pop()


def _read_numeral(src):
    """Read a numeral starting at the cursor and return an int or float.

    Underscores are allowed as digit separators between digits (e.g. 1_000).
    """
    start = src.index
    chars = []
    while True:
        cur = src.current()
        if cur is None:
            break
        if cur.isalnum() or cur == ".":
            chars.append(src.pop())
        elif cur == "_" and chars and _is_digit(chars[-1]) and _is_digit(src.peek(1)):
            src.pop()
        elif cur in "+-" and chars and chars[-1] in ("e", "E"):
            chars.append(src.pop())
        else:
            break
    text = "".join(chars)
    if text.isascii() and text.isdigit():
        return int(text)
    try:
        return float(text)
    except ValueError:
        raise _syntax_error(f"'{text}' is not a numeral", start) from None


def next_token(src):
    """Read the next token from the character Buffer `src`.

    Skips whitespace. Returns a Python number for numerals, a str for
    delimiters, operators and identifiers (including the keyword 'lambda'),
    or None when the input is exhausted. Raises SyntaxError on invalid input.
    """
    _skip_whitespace(src)
    ch = src.current()
    if ch is None:
        return None
    start = src.index
    if ch in DELIMITERS:
        src.pop()
        return ch
    if _is_digit(ch) or (ch == "." and _is_digit(src.peek(1))):
        return _read_numeral(src)
    if ch in "+-%":
        src.pop()
        return ch
    if ch == "*":
        src.pop()
        if src.current() == "*":
            src.pop()
            return "**"
        return "*"
    if ch == "/":
        src.pop()
        if src.current() == "/":
            src.pop()
            return "//"
        return "/"
    if ch.isalpha() or ch == "_":
        chars = []
        while True:
            cur = src.current()
            if cur is None or not (cur.isalnum() or cur == "_"):
                break
            chars.append(src.pop())
        return "".join(chars)
    raise _syntax_error(f"'{ch}' is not a token", start)


def _sign_allowed(tokens):
    """A '+' or '-' directly before a numeral is a sign only where an operand may start."""
    if not tokens:
        return True
    last = tokens[-1]
    return last in ("(", ",", ":") or last in OPERATOR_TOKENS


def tokenize(s):
    """Convert a string into a list of tokens.

    Numerals become Python numbers; every other token becomes a str.
    """
    src = Buffer(s)
    tokens = []
    while True:
        _skip_whitespace(src)
        ch = src.current()
        if ch is None:
            return tokens
        if ch in "+-" and _sign_allowed(tokens) and (
                _is_digit(src.peek(1))
                or (src.peek(1) == "." and _is_digit(src.peek(2)))):
            src.pop()
            value = _read_numeral(src)
            tokens.append(-value if ch == "-" else value)
            continue
        token = next_token(src)
        if token is None:
            return tokens
        tokens.append(token)


# ---------------------------------------------------------------------------
# Parser
# ---------------------------------------------------------------------------

def _is_number(token):
    return isinstance(token, (int, float)) and not isinstance(token, bool)


def _is_name(token):
    return (isinstance(token, str)
            and token != KEYWORD_LAMBDA
            and token not in DELIMITERS
            and token not in OPERATOR_TOKENS
            and len(token) > 0
            and (token[0].isalpha() or token[0] == "_"))


def _expect(src, delimiter):
    token = src.current()
    if token is None:
        raise _incomplete()
    if token != delimiter:
        raise _unexpected(token)
    src.pop()


def _parse_operands(src):
    """Parse call operands; the opening '(' has already been consumed."""
    operands = []
    if src.current() == ")":
        src.pop()
        return operands
    while True:
        operands.append(_parse_expression(src))
        token = src.current()
        if token is None:
            raise _incomplete()
        if token == ",":
            src.pop()
            continue
        if token == ")":
            src.pop()
            return operands
        raise _unexpected(token)


def _parse_lambda(src):
    src.pop()  # consume 'lambda'
    parameters = []
    if src.current() != ":":
        while True:
            token = src.current()
            if token is None:
                raise _incomplete()
            if not _is_name(token):
                raise _unexpected(token)
            if token in parameters:
                raise _syntax_error(f"Duplicate parameter '{token}'")
            parameters.append(token)
            src.pop()
            if src.current() == ",":
                src.pop()
                continue
            break
    _expect(src, ":")
    body = _parse_expression(src)
    return LambdaExpr(parameters, body)


def _parse_primary(src):
    token = src.current()
    if token is None:
        raise _incomplete()
    if token == KEYWORD_LAMBDA:
        return _parse_lambda(src)
    src.pop()
    if _is_number(token):
        return Literal(token)
    if token == "(":
        expr = _parse_expression(src)
        _expect(src, ")")
        return expr
    if _is_name(token):
        return Name(token)
    raise _unexpected(token)


def _parse_call(src):
    expr = _parse_primary(src)
    while src.current() == "(":
        src.pop()
        operands = _parse_operands(src)
        expr = CallExpr(expr, operands)
    return expr


def _parse_power(src):
    base = _parse_call(src)
    if src.current() == POWER_OP:
        src.pop()
        exponent = _parse_unary(src)
        return CallExpr(Name(POWER_OP), [base, exponent])
    return base


def _parse_unary(src):
    token = src.current()
    if token in ("+", "-"):
        src.pop()
        operand = _parse_unary(src)
        if token == "+":
            return operand
        return CallExpr(Name("-"), [operand])
    return _parse_power(src)


def _parse_multiplicative(src):
    left = _parse_unary(src)
    while src.current() in MUL_OPS:
        op = src.pop()
        right = _parse_unary(src)
        left = CallExpr(Name(op), [left, right])
    return left


def _parse_additive(src):
    left = _parse_multiplicative(src)
    while src.current() in ADD_OPS:
        op = src.pop()
        right = _parse_multiplicative(src)
        left = CallExpr(Name(op), [left, right])
    return left


def _parse_expression(src):
    if src.current() is None:
        raise _incomplete()
    return _parse_additive(src)


def read(s):
    """Tokenize the string `s` and parse exactly one expression from it."""
    tokens = tokenize(s)
    src = Buffer(tokens)
    if src.current() is None:
        raise _incomplete()
    expr = _parse_expression(src)
    if src.current() is not None:
        raise _unexpected(src.current())
    return expr
