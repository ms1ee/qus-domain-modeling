"""Lexical analysis (tokenize) and syntax analysis (parse) for PyCombinator."""

from src.buffer import Buffer
from src.expr import Literal, Name, CallExpr, LambdaExpr

DIGITS = "0123456789"
IDENT_START = "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ_"
IDENT_PART = IDENT_START + DIGITS
SYMBOL_CHARS = "+-*/%<>=!&|^~"
MULTI_CHAR_OPERATORS = ("**", "//")
DELIMITERS = ("(", ")", ",", ":")
KEYWORDS = ("lambda",)


def _read_numeral(s, start):
    """Scan a numeral (optionally signed) beginning at index start.

    Return (value, next_index).
    """
    n = len(s)
    j = start
    if j < n and s[j] in "+-":
        j += 1
    while j < n and (s[j] in DIGITS or s[j] == "."):
        j += 1
    if j < n and s[j] in "eE":
        j += 1
        if j < n and s[j] in "+-":
            j += 1
        while j < n and s[j] in DIGITS:
            j += 1
    # Consume any malformed trailing characters so they are reported together.
    while j < n and (s[j].isalnum() or s[j] == "."):
        j += 1
    text = s[start:j]
    try:
        if any(ch in text for ch in ".eE"):
            value = float(text)
        else:
            value = int(text)
    except ValueError:
        raise SyntaxError(f"'{text}' is not a numeral")
    return value, j


def _starts_numeral(s, i):
    """Return True if a numeral begins at index i."""
    n = len(s)
    c = s[i]
    if c in DIGITS:
        return True
    if c == "." and i + 1 < n and s[i + 1] in DIGITS:
        return True
    if c in "+-":
        if i + 1 < n and s[i + 1] in DIGITS:
            return True
        if i + 2 < n and s[i + 1] == "." and s[i + 2] in DIGITS:
            return True
    return False


def tokenize(s):
    """Convert a string into a list of tokens.

    Numeral tokens are Python numbers; every other token is a str.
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
        elif _starts_numeral(s, i):
            value, i = _read_numeral(s, i)
            tokens.append(value)
        elif c in IDENT_START:
            j = i + 1
            while j < n and s[j] in IDENT_PART:
                j += 1
            tokens.append(s[i:j])
            i = j
        elif c in SYMBOL_CHARS:
            two = s[i:i + 2]
            if two in MULTI_CHAR_OPERATORS:
                tokens.append(two)
                i += 2
            else:
                tokens.append(c)
                i += 1
        else:
            raise SyntaxError(f"'{c}' is not a token")
    return tokens


def next_token(src: Buffer):
    """Consume and return the next token from the buffer.

    Raises SyntaxError("Incomplete expression") if the buffer is exhausted.
    """
    if not src.has_more():
        raise SyntaxError("Incomplete expression")
    return src.pop()


def _is_name(token):
    return isinstance(token, str) and token not in DELIMITERS and token not in KEYWORDS


def _is_identifier(token):
    return _is_name(token) and token[0] in IDENT_START


def _is_number(token):
    return isinstance(token, (int, float))


def _expect(src, expected):
    token = next_token(src)
    if token != expected:
        raise SyntaxError(f"Expected '{expected}' but got '{token}'")


def _read_call_args(src):
    """Parse call arguments after the opening parenthesis has been consumed."""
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
            raise SyntaxError(f"Unexpected token '{token}'")


def _read_lambda(src):
    """Parse a lambda expression after the 'lambda' keyword has been consumed."""
    params = []
    token = next_token(src)
    while token != ":":
        if not _is_identifier(token):
            raise SyntaxError(f"'{token}' is not a valid parameter name")
        if token in params:
            raise SyntaxError(f"Duplicate parameter name '{token}'")
        params.append(token)
        token = next_token(src)
        if token == ",":
            token = next_token(src)
        elif token != ":":
            raise SyntaxError(f"Unexpected token '{token}'")
    body = _read_expr(src)
    return LambdaExpr(params, body)


def _read_expr(src):
    """Parse one expression, including any trailing call suffixes."""
    token = next_token(src)
    if isinstance(token, str) and token == "lambda":
        expr = _read_lambda(src)
    elif isinstance(token, str) and token == "(":
        expr = _read_expr(src)
        _expect(src, ")")
    elif _is_number(token):
        expr = Literal(token)
    elif _is_name(token):
        expr = Name(token)
    else:
        raise SyntaxError(f"Unexpected token '{token}'")

    while src.has_more() and src.current() == "(":
        src.pop()
        expr = CallExpr(expr, _read_call_args(src))
    return expr


def read(s: str):
    """Tokenize the string and parse exactly one expression from it."""
    src = Buffer(tokenize(s))
    if not src.has_more():
        raise SyntaxError("Incomplete expression")
    expr = _read_expr(src)
    if src.has_more():
        raise SyntaxError(f"Unexpected token '{src.current()}'")
    return expr
