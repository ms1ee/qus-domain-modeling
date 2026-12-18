"""Lexical analysis (tokenize) and syntactic analysis (parse) of PyCombinator code."""

from src.buffer import Buffer
from src.expr import CallExpr, LambdaExpr, Literal, Name

DELIMITERS = ("(", ")", ",", ":")
KEYWORDS = ("lambda",)


def _is_digit(c):
    return c is not None and "0" <= c <= "9"


def _is_letter(c):
    return c is not None and (("a" <= c <= "z") or ("A" <= c <= "Z") or c == "_")


def _is_ident_char(c):
    return _is_letter(c) or _is_digit(c)


def _make_numeral(text):
    try:
        if "." in text:
            return float(text)
        return int(text)
    except ValueError:
        raise SyntaxError(f"'{text}' is not a numeral") from None


def next_token(src: Buffer):
    """Read one token from a character Buffer. Return None when input is exhausted."""
    while src.current() is not None and src.current().isspace():
        src.pop()
    c = src.current()
    if c is None:
        return None
    if c in DELIMITERS:
        src.pop()
        return c
    if _is_digit(c) or c in "-.":
        text = src.pop()
        while _is_digit(src.current()) or src.current() == ".":
            text += src.pop()
        return _make_numeral(text)
    if _is_letter(c):
        text = ""
        while _is_ident_char(src.current()):
            text += src.pop()
        return text
    raise SyntaxError(f"'{c}' is not a token")


def tokenize(s: str) -> list:
    """Convert a string into a list of tokens (numerals as numbers, others as str)."""
    src = Buffer(s)
    tokens = []
    while src.current() is not None:
        token = next_token(src)
        if token is not None:
            tokens.append(token)
    return tokens


def _is_number(token):
    return isinstance(token, (int, float)) and not isinstance(token, bool)


def _is_name(token):
    return (
        isinstance(token, str)
        and token not in DELIMITERS
        and token not in KEYWORDS
    )


def _expect(src, symbol):
    token = src.current()
    if token is None:
        raise SyntaxError("Incomplete expression")
    if token != symbol:
        raise SyntaxError(f"Expected '{symbol}' but got '{token}'")
    src.pop()


def _parse_operands(src):
    """Parse call operands; the opening parenthesis has already been consumed."""
    operands = []
    if src.current() == ")":
        src.pop()
        return operands
    while True:
        operands.append(_parse_expr(src))
        token = src.current()
        if token == ",":
            src.pop()
            continue
        if token == ")":
            src.pop()
            return operands
        if token is None:
            raise SyntaxError("Incomplete expression")
        raise SyntaxError(f"Unexpected token '{token}'")


def _parse_lambda(src):
    src.pop()  # 'lambda'
    parameters = []
    if src.current() != ":":
        while True:
            token = src.current()
            if token is None:
                raise SyntaxError("Incomplete expression")
            if not _is_name(token):
                raise SyntaxError(f"'{token}' is not a valid parameter name")
            src.pop()
            parameters.append(token)
            if src.current() == ",":
                src.pop()
                continue
            break
        if len(set(parameters)) != len(parameters):
            raise SyntaxError("Duplicate parameter name in lambda expression")
    _expect(src, ":")
    body = _parse_expr(src)
    return LambdaExpr(parameters, body)


def _parse_expr(src):
    token = src.current()
    if token is None:
        raise SyntaxError("Incomplete expression")
    if token == "lambda":
        expr = _parse_lambda(src)
    elif token == "(":
        src.pop()
        expr = _parse_expr(src)
        _expect(src, ")")
    elif _is_number(token):
        src.pop()
        expr = Literal(token)
    elif _is_name(token):
        src.pop()
        expr = Name(token)
    else:
        raise SyntaxError(f"Unexpected token '{token}'")
    while src.current() == "(":
        src.pop()
        operands = _parse_operands(src)
        expr = CallExpr(expr, operands)
    return expr


def read(s: str):
    """Tokenize the string and parse exactly one expression from it."""
    src = Buffer(tokenize(s))
    expr = _parse_expr(src)
    if src.current() is not None:
        raise SyntaxError(f"Unexpected token '{src.current()}'")
    return expr
