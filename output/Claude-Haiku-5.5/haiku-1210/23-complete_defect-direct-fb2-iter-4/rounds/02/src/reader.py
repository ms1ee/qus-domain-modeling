"""Lexical and syntactic analysis of PyCombinator source text."""

from src.buffer import Buffer
from src.expr import Literal, Name, CallExpr, LambdaExpr

DELIMITERS = ("(", ")", ",", ":")
KEYWORDS = ("lambda",)
DIGITS = "0123456789"
SIGNS = "+-"


def _parse_numeral(text):
    try:
        return int(text)
    except ValueError:
        pass
    try:
        return float(text)
    except ValueError:
        raise SyntaxError(f"'{text}' is not a numeral") from None


def _starts_numeral(s, k):
    n = len(s)
    if k >= n:
        return False
    if s[k] in DIGITS:
        return True
    return s[k] == "." and k + 1 < n and s[k + 1] in DIGITS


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
            continue
        if c in DELIMITERS:
            tokens.append(c)
            i += 1
            continue
        if _starts_numeral(s, i) or (c in SIGNS and _starts_numeral(s, i + 1)):
            j = i + 1 if c in SIGNS else i
            while j < n and (s[j] in DIGITS or s[j] == "." or s[j].isalpha()):
                j += 1
            tokens.append(_parse_numeral(s[i:j]))
            i = j
            continue
        if c.isalpha() or c == "_":
            j = i
            while j < n and (s[j].isalnum() or s[j] == "_"):
                j += 1
            tokens.append(s[i:j])
            i = j
            continue
        raise SyntaxError(f"'{c}' is not a token")
    return tokens


def next_token(src: Buffer):
    """Consume and return the next token of the buffer.

    Raises SyntaxError if the input ends before the expression is complete.
    """
    tok = src.current()
    if tok is None:
        raise SyntaxError("Incomplete expression")
    src.advance()
    return tok


def _is_name(tok):
    return (
        isinstance(tok, str)
        and tok != ""
        and tok not in DELIMITERS
        and tok not in KEYWORDS
        and (tok[0].isalpha() or tok[0] == "_")
    )


def _read_lambda(src):
    parameters = []
    if src.current() == ":":
        next_token(src)
    else:
        while True:
            tok = next_token(src)
            if not _is_name(tok):
                raise SyntaxError(f"'{tok}' is not a parameter name")
            parameters.append(tok)
            tok = next_token(src)
            if tok == ":":
                break
            if tok != ",":
                raise SyntaxError(f"Expected ',' or ':' but got '{tok}'")
    body = _read_expr(src)
    return LambdaExpr(parameters, body)


def _read_primary(src):
    tok = next_token(src)
    if isinstance(tok, (int, float)):
        return Literal(tok)
    if tok == "(":
        expr = _read_expr(src)
        close = next_token(src)
        if close != ")":
            raise SyntaxError(f"Expected ')' but got '{close}'")
        return expr
    if tok == "lambda":
        return _read_lambda(src)
    if _is_name(tok):
        return Name(tok)
    raise SyntaxError(f"Unexpected token '{tok}'")


def _read_expr(src):
    expr = _read_primary(src)
    while src.current() == "(":
        next_token(src)
        args = []
        if src.current() == ")":
            next_token(src)
        else:
            while True:
                args.append(_read_expr(src))
                tok = next_token(src)
                if tok == ")":
                    break
                if tok != ",":
                    raise SyntaxError(f"Expected ',' or ')' but got '{tok}'")
        expr = CallExpr(expr, args)
    return expr


def read(s: str):
    """Tokenize the string and parse exactly one expression from it."""
    tokens = tokenize(s)
    src = Buffer(tokens)
    expr = _read_expr(src)
    if src.current() is not None:
        raise SyntaxError(f"Unexpected token '{src.current()}'")
    return expr
