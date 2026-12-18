"""Lexical analysis and parsing of PyCombinator source text."""
import re

from src.buffer import Buffer
from src.expr import Literal, Name, CallExpr, LambdaExpr

DELIMITERS = "(),:"
KEYWORDS = ("lambda",)

INT_RE = re.compile(r"-?[0-9]+")
FLOAT_RE = re.compile(r"-?(?:[0-9]+\.[0-9]*|\.[0-9]+)")


def _is_digit(ch):
    return len(ch) == 1 and "0" <= ch <= "9"


def _is_word_char(ch):
    return ch.isalnum() or ch in "_."


def _parse_numeral(text):
    if INT_RE.fullmatch(text):
        return int(text)
    if FLOAT_RE.fullmatch(text):
        return float(text)
    raise SyntaxError(f"'{text}' is not a numeral")


def tokenize(s):
    """Split source text into tokens.

    Numeral tokens are returned as Python numbers; every other token is a str.
    """
    tokens = []
    i = 0
    n = len(s)
    while i < n:
        ch = s[i]
        if ch.isspace():
            i += 1
            continue
        if ch in DELIMITERS:
            tokens.append(ch)
            i += 1
            continue
        nxt = s[i + 1] if i + 1 < n else ""
        starts_numeral = (
            _is_digit(ch)
            or (ch == "-" and (_is_digit(nxt) or nxt == "."))
            or (ch == "." and _is_digit(nxt))
        )
        if starts_numeral:
            j = i + 1
            while j < n and _is_word_char(s[j]):
                j += 1
            tokens.append(_parse_numeral(s[i:j]))
            i = j
        elif ch.isalpha() or ch == "_":
            j = i + 1
            while j < n and (s[j].isalnum() or s[j] == "_"):
                j += 1
            tokens.append(s[i:j])
            i = j
        else:
            raise SyntaxError(f"'{ch}' is not a token")
    return tokens


def next_token(src: Buffer):
    """Consume and return the next token of the buffer."""
    if not src.has_more():
        raise SyntaxError("Incomplete expression")
    return src.pop()


def _is_name(tok):
    return (
        isinstance(tok, str)
        and tok not in DELIMITERS
        and tok not in KEYWORDS
        and (tok[0].isalpha() or tok[0] == "_")
    )


def _read_expr(src):
    if not src.has_more():
        raise SyntaxError("Incomplete expression")
    if src.current() == "lambda":
        return _read_lambda(src)
    return _read_call(src)


def _read_lambda(src):
    next_token(src)  # consume 'lambda'
    parameters = []
    tok = next_token(src)
    if tok != ":":
        while True:
            if not _is_name(tok):
                raise SyntaxError(f"'{tok}' is not a parameter name")
            parameters.append(tok)
            sep = next_token(src)
            if sep == ":":
                break
            if sep != ",":
                raise SyntaxError(f"'{sep}' is unexpected in parameter list")
            tok = next_token(src)
    body = _read_expr(src)
    return LambdaExpr(parameters, body)


def _read_call(src):
    expr = _read_primary(src)
    while src.has_more() and src.current() == "(":
        next_token(src)  # consume '('
        operands = []
        if src.has_more() and src.current() == ")":
            next_token(src)
        else:
            while True:
                operands.append(_read_expr(src))
                tok = next_token(src)
                if tok == ")":
                    break
                if tok != ",":
                    raise SyntaxError(f"'{tok}' is unexpected in argument list")
        expr = CallExpr(expr, operands)
    return expr


def _read_primary(src):
    tok = next_token(src)
    if isinstance(tok, (int, float)):
        return Literal(tok)
    if tok == "(":
        expr = _read_expr(src)
        close = next_token(src)
        if close != ")":
            raise SyntaxError(f"'{close}' is unexpected, expected ')'")
        return expr
    if _is_name(tok):
        return Name(tok)
    raise SyntaxError(f"'{tok}' is unexpected here")


def read(s: str):
    """Tokenize the string and parse exactly one expression from it."""
    tokens = tokenize(s)
    src = Buffer(tokens)
    expr = _read_expr(src)
    if src.has_more():
        raise SyntaxError(f"'{src.current()}' is unexpected after the expression")
    return expr
