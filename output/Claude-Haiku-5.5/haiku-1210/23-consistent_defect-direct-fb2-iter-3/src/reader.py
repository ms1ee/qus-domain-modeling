"""Lexical analysis (tokenize) and syntax analysis (parse) for PyCombinator."""
import re

from src.buffer import Buffer
from src.expr import CallExpr, LambdaExpr, Literal, Name

_DELIMITERS = ("(", ")", ",", ":")
_KEYWORDS = ("lambda",)
_NUMERAL_RE = re.compile(r"-?[0-9]+(\.[0-9]+)?")


def _is_ident_start(c):
    return c.isascii() and (c.isalpha() or c == "_")


def _is_ident_char(c):
    return c.isascii() and (c.isalnum() or c == "_")


def _is_numeral_start(c):
    return (c.isascii() and c.isdigit()) or c in "-."


def _is_numeral_char(c):
    return c.isascii() and (c.isalnum() or c in "_.-")


def _make_numeral(text):
    if not _NUMERAL_RE.fullmatch(text):
        raise SyntaxError(f"'{text}' is not a numeral")
    if "." in text:
        return float(text)
    return int(text)


def tokenize(s):
    """Convert a string into a list of tokens.

    Numerals become Python numbers; every other token is a str.
    """
    tokens = []
    i = 0
    n = len(s)
    while i < n:
        c = s[i]
        if c.isspace():
            i += 1
        elif c in _DELIMITERS:
            tokens.append(c)
            i += 1
        elif _is_ident_start(c):
            j = i + 1
            while j < n and _is_ident_char(s[j]):
                j += 1
            tokens.append(s[i:j])
            i = j
        elif _is_numeral_start(c):
            j = i + 1
            while j < n and _is_numeral_char(s[j]):
                j += 1
            tokens.append(_make_numeral(s[i:j]))
            i = j
        else:
            raise SyntaxError(f"'{c}' is not a token")
    return tokens


def next_token(src):
    """Consume and return the next token of the buffer.

    Raises SyntaxError("Incomplete expression") if no tokens remain.
    """
    if not src.has_more():
        raise SyntaxError("Incomplete expression")
    tok = src.current()
    src.advance()
    return tok


def _unexpected(tok):
    return SyntaxError(f"Unexpected token '{tok}'")


def _peek_is(src, expected):
    return src.has_more() and src.current() == expected


def _is_numeral(tok):
    return isinstance(tok, (int, float)) and not isinstance(tok, bool)


def _is_name(tok):
    return isinstance(tok, str) and tok not in _DELIMITERS and tok not in _KEYWORDS


def _parse_expression(src):
    expr = _parse_primary(src)
    while _peek_is(src, "("):
        next_token(src)
        operands = _parse_operands(src)
        expr = CallExpr(expr, operands)
    return expr


def _parse_operands(src):
    """Parse call operands after an opening parenthesis, consuming the ')'."""
    operands = []
    if _peek_is(src, ")"):
        next_token(src)
        return operands
    while True:
        operands.append(_parse_expression(src))
        tok = next_token(src)
        if tok == ")" and isinstance(tok, str):
            return operands
        if tok == "," and isinstance(tok, str):
            continue
        raise _unexpected(tok)


def _parse_lambda(src):
    """Parse the parameters and body of a lambda; 'lambda' is already consumed."""
    params = []
    if _peek_is(src, ":"):
        next_token(src)
    else:
        while True:
            name = next_token(src)
            if not _is_name(name):
                raise _unexpected(name)
            params.append(name)
            sep = next_token(src)
            if isinstance(sep, str) and sep == ":":
                break
            if not (isinstance(sep, str) and sep == ","):
                raise _unexpected(sep)
    body = _parse_expression(src)
    return LambdaExpr(params, body)


def _parse_primary(src):
    tok = next_token(src)
    if _is_numeral(tok):
        return Literal(tok)
    if isinstance(tok, str):
        if tok == "(":
            expr = _parse_expression(src)
            close = next_token(src)
            if not (isinstance(close, str) and close == ")"):
                raise _unexpected(close)
            return expr
        if tok == "lambda":
            return _parse_lambda(src)
        if _is_name(tok):
            return Name(tok)
    raise _unexpected(tok)


def read(s):
    """Tokenize the string and parse exactly one expression from it."""
    src = Buffer(tokenize(s))
    expr = _parse_expression(src)
    if src.has_more():
        raise _unexpected(src.current())
    return expr
