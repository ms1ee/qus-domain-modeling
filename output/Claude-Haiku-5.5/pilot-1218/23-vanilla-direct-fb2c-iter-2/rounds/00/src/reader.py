import re

from src.buffer import Buffer
from src.expr import Literal, Name, CallExpr, LambdaExpr

DELIMITERS = ("(", ")", ",", ":")
KEYWORDS = ("lambda",)
_DIGITS = "0123456789"
_NUMERAL_PATTERN = re.compile(r"-?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)")


def _is_numeral_start(s, i):
    """Return True if the character at index i starts a numeral."""
    c = s[i]
    if c in _DIGITS:
        return True
    if c in "-.":
        if i + 1 >= len(s):
            return False
        nxt = s[i + 1]
        return nxt in _DIGITS or (c == "-" and nxt == ".")
    return False


def tokenize(s):
    """Split a string into tokens.

    Numerals become Python int/float values; every other token is a str.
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
        elif _is_numeral_start(s, i):
            j = i + 1
            while j < n and (s[j].isalnum() or s[j] == "."):
                j += 1
            text = s[i:j]
            if not _NUMERAL_PATTERN.fullmatch(text):
                raise SyntaxError(f"'{text}' is not a numeral")
            tokens.append(float(text) if "." in text else int(text))
            i = j
        elif c.isalpha() or c == "_":
            j = i + 1
            while j < n and (s[j].isalnum() or s[j] == "_"):
                j += 1
            tokens.append(s[i:j])
            i = j
        else:
            raise SyntaxError(f"'{c}' is not a token")
    return tokens


def next_token(src):
    """Consume and return the next token of the buffer."""
    if not src.has_more():
        raise SyntaxError("Incomplete expression")
    return src.pop()


def _is_identifier(token):
    return (
        isinstance(token, str)
        and token not in DELIMITERS
        and token not in KEYWORDS
        and token.isidentifier()
    )


def _expect(src, expected):
    token = next_token(src)
    if token != expected:
        raise SyntaxError(f"Expected '{expected}' but got '{token}'")


def _parse_arguments(src):
    """Parse call arguments after '(' has been consumed, including the ')'."""
    operands = []
    if src.current() == ")":
        src.pop()
        return operands
    while True:
        operands.append(_parse_expr(src))
        token = next_token(src)
        if token == ")":
            break
        if token != ",":
            raise SyntaxError(f"Expected ',' or ')' but got '{token}'")
    return operands


def _parse_lambda(src):
    """Parse a lambda expression after the 'lambda' keyword has been consumed."""
    parameters = []
    if src.current() != ":":
        while True:
            name = next_token(src)
            if not _is_identifier(name):
                raise SyntaxError(f"'{name}' is not a valid parameter name")
            parameters.append(name)
            if src.current() == ",":
                src.pop()
                continue
            break
    _expect(src, ":")
    body = _parse_expr(src)
    return LambdaExpr(parameters, body)


def _parse_expr(src):
    token = next_token(src)
    if isinstance(token, (int, float)):
        base = Literal(token)
    elif token == "lambda":
        return _parse_lambda(src)
    elif token == "(":
        base = _parse_expr(src)
        _expect(src, ")")
    elif _is_identifier(token):
        base = Name(token)
    else:
        raise SyntaxError(f"'{token}' is not a valid start of an expression")

    while src.has_more() and src.current() == "(":
        src.pop()
        base = CallExpr(base, _parse_arguments(src))
    return base


def read(s):
    """Tokenize the string and parse exactly one expression from it."""
    src = Buffer(tokenize(s))
    if not src.has_more():
        raise SyntaxError("Incomplete expression")
    expr = _parse_expr(src)
    if src.has_more():
        raise SyntaxError(f"Unexpected '{src.current()}' after the expression")
    return expr
