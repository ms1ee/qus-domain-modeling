"""Lexical analysis (tokenize) and syntax analysis (read) for PyCombinator."""

from src.buffer import Buffer
from src.expr import Literal, Name, CallExpr, LambdaExpr

DIGITS = "0123456789"
LETTERS = "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ"
DELIMITERS = "(),:"
OPERATOR_CHARS = "+-*/%"
SUM_OPERATORS = ("+", "-")
TERM_OPERATORS = ("*", "/", "//", "%")
POWER_OPERATOR = "**"
KEYWORD_LAMBDA = "lambda"


def _parse_numeral(text):
    """Convert numeral text to an int or float, raising SyntaxError if malformed."""
    try:
        return int(text)
    except ValueError:
        pass
    try:
        return float(text)
    except ValueError:
        raise SyntaxError(f"'{text}' is not a numeral") from None


def _starts_numeral(s, i, n):
    """Return True if a numeral (possibly signed) starts at position i."""
    c = s[i]
    if c in DIGITS:
        return True
    if c == ".":
        return i + 1 < n and s[i + 1] in DIGITS
    if c in "+-":
        if i + 1 >= n:
            return False
        nxt = s[i + 1]
        if nxt in DIGITS:
            return True
        return nxt == "." and i + 2 < n and s[i + 2] in DIGITS
    return False


def _is_operand_end(token):
    """Return True if the token can end an operand (so a following +/- is binary)."""
    if _is_number(token):
        return True
    if token == ")":
        return True
    if isinstance(token, str) and token and token != KEYWORD_LAMBDA:
        return token[0] in LETTERS or token[0] == "_"
    return False


def tokenize(s):
    """Split source text into tokens.

    Numerals become Python numbers; every other token is a str.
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
        elif _starts_numeral(s, i, n) and not (
            c in "+-" and tokens and _is_operand_end(tokens[-1])
        ):
            j = i + 1
            while j < n and (s[j] in DIGITS or s[j] in LETTERS or s[j] == "."):
                j += 1
            tokens.append(_parse_numeral(s[i:j]))
            i = j
        elif c == "*" and i + 1 < n and s[i + 1] == "*":
            tokens.append("**")
            i += 2
        elif c == "/" and i + 1 < n and s[i + 1] == "/":
            tokens.append("//")
            i += 2
        elif c in OPERATOR_CHARS:
            tokens.append(c)
            i += 1
        elif c in LETTERS or c == "_":
            j = i + 1
            while j < n and (s[j] in LETTERS or s[j] in DIGITS or s[j] == "_"):
                j += 1
            tokens.append(s[i:j])
            i = j
        else:
            raise SyntaxError(f"'{c}' is not a token")
    return tokens


def next_token(src):
    """Consume and return the next token of the buffer.

    Raises SyntaxError("Incomplete expression") when the input is exhausted.
    """
    token = src.current()
    if token is None:
        raise SyntaxError("Incomplete expression")
    src.pop()
    return token


def _is_number(token):
    return isinstance(token, (int, float)) and not isinstance(token, bool)


def _is_identifier(token):
    return (
        isinstance(token, str)
        and token not in DELIMITERS
        and token != KEYWORD_LAMBDA
    )


def _unexpected(token):
    return SyntaxError(f"Unexpected token '{token}'")


def read(s):
    """Tokenize the source string and parse exactly one expression from it."""
    src = Buffer(tokenize(s))
    expr = _read_expr(src)
    leftover = src.current()
    if leftover is not None:
        raise _unexpected(leftover)
    return expr


def _read_expr(src):
    """Lowest-precedence level: additive infix operators."""
    left = _read_term(src)
    while src.current() in SUM_OPERATORS:
        op = src.pop()
        right = _read_term(src)
        left = CallExpr(Name(op), [left, right])
    return left


def _read_term(src):
    """Multiplicative infix operators."""
    left = _read_factor(src)
    while src.current() in TERM_OPERATORS:
        op = src.pop()
        right = _read_factor(src)
        left = CallExpr(Name(op), [left, right])
    return left


def _read_factor(src):
    """Unary +/- and the right-associative power operator."""
    token = src.current()
    if token in SUM_OPERATORS and src.peek() != "(":
        src.pop()
        operand = _read_factor(src)
        return CallExpr(Name(token), [operand])
    base = _read_postfix(src)
    if src.current() == POWER_OPERATOR:
        src.pop()
        exponent = _read_factor(src)
        return CallExpr(Name(POWER_OPERATOR), [base, exponent])
    return base


def _read_postfix(src):
    """A primary expression followed by any number of call suffixes."""
    expr = _read_primary(src)
    while src.current() == "(":
        src.pop()
        operands = _read_call_arguments(src)
        expr = CallExpr(expr, operands)
    return expr


def _read_primary(src):
    token = next_token(src)
    if _is_number(token):
        return Literal(token)
    if token == KEYWORD_LAMBDA:
        return _read_lambda(src)
    if _is_identifier(token):
        return Name(token)
    if token == "(":
        expr = _read_expr(src)
        closing = next_token(src)
        if closing != ")":
            raise _unexpected(closing)
        return expr
    raise _unexpected(token)


def _read_lambda(src):
    params = []
    token = next_token(src)
    if token != ":":
        while True:
            if not _is_identifier(token):
                raise _unexpected(token)
            params.append(token)
            token = next_token(src)
            if token == ":":
                break
            if token != ",":
                raise _unexpected(token)
            token = next_token(src)
    body = _read_expr(src)
    return LambdaExpr(params, body)


def _read_call_arguments(src):
    """Read arguments after an opening '(' has been consumed, through the ')'."""
    args = []
    if src.current() == ")":
        src.pop()
        return args
    while True:
        args.append(_read_expr(src))
        token = next_token(src)
        if token == ")":
            return args
        if token != ",":
            raise _unexpected(token)
