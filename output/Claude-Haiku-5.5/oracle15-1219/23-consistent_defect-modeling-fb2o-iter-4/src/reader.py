"""Lexical analysis (tokenize) and syntax analysis (parsing) of PyCombinator code."""

import re

from src.buffer import Buffer
from src.expr import CallExpr, LambdaExpr, Literal, Name

_DELIMITERS = "(),:"
_NUMERAL_RE = re.compile(r"-?(\d+(\.\d*)?|\.\d+)")


def _syntax_error(message, position):
    err = SyntaxError(message)
    err.offset = position + 1
    return err


def _to_number(text):
    if "." in text:
        return float(text)
    return int(text)


def _scan(s):
    """Return a list of (token, position) pairs for the source string s."""
    results = []
    i = 0
    n = len(s)
    while i < n:
        c = s[i]
        if c.isspace():
            i += 1
            continue
        if c in _DELIMITERS:
            results.append((c, i))
            i += 1
            continue
        if c.isdigit() or c == "." or (
            c == "-" and i + 1 < n and (s[i + 1].isdigit() or s[i + 1] == ".")
        ):
            j = i + 1
            while j < n and (s[j].isalnum() or s[j] in "._"):
                j += 1
            text = s[i:j]
            if not _NUMERAL_RE.fullmatch(text):
                raise _syntax_error(f"'{text}' is not a numeral", i)
            results.append((_to_number(text), i))
            i = j
            continue
        if c.isalpha() or c == "_":
            j = i + 1
            while j < n and (s[j].isalnum() or s[j] == "_"):
                j += 1
            word = s[i:j]
            results.append((word, i))
            i = j
            continue
        raise _syntax_error(f"'{c}' is not a token", i)
    return results


def tokenize(s):
    """Split s into tokens.

    Numerals become Python numbers (int or float); every other token is a str.
    """
    return [token for token, _ in _scan(s)]


def next_token(src):
    """Consume and return the next token from the Buffer src."""
    if not src.has_more():
        raise SyntaxError("Incomplete expression")
    return src.pop()


def _is_number(tok):
    return isinstance(tok, (int, float)) and not isinstance(tok, bool)


def _is_name(tok):
    return isinstance(tok, str) and tok != "lambda" and (tok[0].isalpha() or tok[0] == "_")


def _unexpected(tok):
    return f"Unexpected token '{tok}'"


def _read_expr(src):
    tok = src.current()
    if tok is None:
        raise SyntaxError("Incomplete expression")
    if isinstance(tok, str) and tok == "lambda":
        return _read_lambda(src)
    return _read_call(src)


def _read_lambda(src):
    next_token(src)  # consume 'lambda'
    params = []
    tok = src.current()
    if tok is None:
        raise SyntaxError("Incomplete expression")
    if not (isinstance(tok, str) and tok == ":"):
        while True:
            name_tok = next_token(src)
            if not _is_name(name_tok):
                raise SyntaxError(_unexpected(name_tok))
            params.append(name_tok)
            if src.current() == ",":
                next_token(src)
                continue
            break
    colon = next_token(src)
    if colon != ":":
        raise SyntaxError(_unexpected(colon))
    body = _read_expr(src)
    return LambdaExpr(params, body)


def _read_call(src):
    expr = _read_primary(src)
    while src.current() == "(":
        next_token(src)  # consume '('
        operands = []
        if src.current() == ")":
            next_token(src)
        else:
            while True:
                operands.append(_read_expr(src))
                tok = next_token(src)
                if tok == ")":
                    break
                if tok != ",":
                    raise SyntaxError(_unexpected(tok))
        expr = CallExpr(expr, operands)
    return expr


def _read_primary(src):
    tok = next_token(src)
    if _is_number(tok):
        return Literal(tok)
    if _is_name(tok):
        return Name(tok)
    if tok == "(":
        expr = _read_expr(src)
        close = next_token(src)
        if close != ")":
            raise SyntaxError(_unexpected(close))
        return expr
    raise SyntaxError(_unexpected(tok))


def read(s):
    """Tokenize s and parse exactly one expression from it."""
    pairs = _scan(s)
    tokens = [token for token, _ in pairs]
    positions = [pos for _, pos in pairs]
    src = Buffer(tokens, positions)
    try:
        if not src.has_more():
            raise SyntaxError("Incomplete expression")
        expr = _read_expr(src)
        if src.has_more():
            raise SyntaxError(_unexpected(src.current()))
    except SyntaxError as err:
        if getattr(err, "offset", None) is None:
            err.offset = src.column()
        raise
    return expr
