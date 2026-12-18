import re

from src.buffer import Buffer
from src.expr import CallExpr, LambdaExpr, Literal, Name

DELIMITERS = ("(", ")", ",", ":")
KEYWORD_LAMBDA = "lambda"

_NUMERAL_RE = re.compile(r"-?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)")


def _is_word_char(ch):
    return ch.isascii() and (ch.isalnum() or ch in "._")


def _is_digit(ch):
    return "0" <= ch <= "9"


def _is_identifier_start(ch):
    return ch.isascii() and (ch.isalpha() or ch == "_")


def _is_identifier_char(ch):
    return ch.isascii() and (ch.isalnum() or ch == "_")


def _starts_numeral(s, i):
    j = i + 1 if s[i] == "-" else i
    if j >= len(s):
        return False
    if _is_digit(s[j]):
        return True
    return s[j] == "." and j + 1 < len(s) and _is_digit(s[j + 1])


def tokenize(s):
    """Convert a string into a list of tokens.

    Numerals become Python numbers (int or float); every other token is a str.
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
            j = i + 1
            while j < n and _is_word_char(s[j]):
                j += 1
            text = s[i:j]
            if not _NUMERAL_RE.fullmatch(text):
                raise SyntaxError(f"'{text}' is not a numeral")
            tokens.append(float(text) if "." in text else int(text))
            i = j
        elif _is_identifier_start(c):
            j = i + 1
            while j < n and _is_identifier_char(s[j]):
                j += 1
            tokens.append(s[i:j])
            i = j
        else:
            raise SyntaxError(f"'{c}' is not a token")
    return tokens


def next_token(src):
    """Consume and return the next token of the buffer.

    Raises SyntaxError if the buffer is exhausted.
    """
    if not src.has_more():
        raise SyntaxError("Incomplete expression")
    return src.pop()


def _is_numeral(token):
    return isinstance(token, (int, float)) and not isinstance(token, bool)


def _is_name(token):
    return isinstance(token, str) and (token[0].isalpha() or token[0] == "_")


def _unexpected(token):
    return SyntaxError(f"Unexpected token '{token}'")


def _expect(src, delimiter):
    if not src.has_more():
        raise SyntaxError("Incomplete expression")
    token = src.pop()
    if token != delimiter:
        raise _unexpected(token)


def _parse_name(src):
    token = next_token(src)
    if not _is_name(token) or token == KEYWORD_LAMBDA:
        raise _unexpected(token)
    return token


def _parse_args(src):
    """Parse call arguments; the opening '(' has already been consumed."""
    args = []
    if src.current() == ")":
        src.pop()
        return args
    while True:
        args.append(_parse_expr(src))
        token = next_token(src)
        if token == ")":
            return args
        if token != ",":
            raise _unexpected(token)


def _parse_primary(src):
    token = next_token(src)
    if _is_numeral(token):
        return Literal(token)
    if token == "(":
        expr = _parse_expr(src)
        _expect(src, ")")
        return expr
    if token == KEYWORD_LAMBDA:
        parameters = []
        if src.current() != ":":
            parameters.append(_parse_name(src))
            while src.current() == ",":
                src.pop()
                parameters.append(_parse_name(src))
        _expect(src, ":")
        body = _parse_expr(src)
        return LambdaExpr(parameters, body)
    if _is_name(token):
        return Name(token)
    raise _unexpected(token)


def _parse_expr(src):
    expr = _parse_primary(src)
    while src.current() == "(":
        src.pop()
        operands = _parse_args(src)
        expr = CallExpr(expr, operands)
    return expr


def read(s):
    """Tokenize the string and parse exactly one expression from it."""
    src = Buffer(tokenize(s))
    expr = _parse_expr(src)
    if src.has_more():
        raise _unexpected(src.current())
    return expr
