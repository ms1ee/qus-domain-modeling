"""Lexical analysis (tokenize) and syntactic analysis (parse) for PyCombinator."""

from src.buffer import Buffer
from src.expr import Literal, Name, CallExpr, LambdaExpr

DELIMITERS = ("(", ")", ",", ":")
KEYWORDS = ("lambda",)


def _is_digit(ch):
    return "0" <= ch <= "9"


def _is_ident_start(ch):
    return ch == "_" or ("a" <= ch <= "z") or ("A" <= ch <= "Z")


def _is_ident_part(ch):
    return _is_ident_start(ch) or _is_digit(ch)


def _syntax_error(message, position=None):
    err = SyntaxError(message)
    err.position = position
    return err


def _parse_numeral(text, position):
    try:
        return int(text)
    except ValueError:
        pass
    try:
        return float(text)
    except ValueError:
        raise _syntax_error(f"'{text}' is not a numeral", position) from None


def tokenize(s):
    """Convert a string into a list of tokens.

    Numeral tokens are Python numbers; every other token is a str.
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
        if _is_digit(ch):
            start = i
            i += 1
            while i < n:
                c = s[i]
                if c in "eE" and i + 1 < n and s[i + 1] in "+-":
                    i += 2
                elif _is_ident_part(c) or c == ".":
                    i += 1
                else:
                    break
            tokens.append(_parse_numeral(s[start:i], start))
            continue
        if _is_ident_start(ch):
            start = i
            i += 1
            while i < n and _is_ident_part(s[i]):
                i += 1
            tokens.append(s[start:i])
            continue
        raise _syntax_error(f"'{ch}' is not a token", i)
    return tokens


def next_token(src: Buffer):
    """Consume and return the next token of the buffer.

    Raises SyntaxError("Incomplete expression") at the end of input.
    """
    return src.pop()


def _peek(src):
    return src.current()


def _is_identifier(token):
    return (
        isinstance(token, str)
        and token not in DELIMITERS
        and token not in KEYWORDS
        and len(token) > 0
        and _is_ident_start(token[0])
    )


def _read_expr(src):
    if _peek(src) == "lambda":
        next_token(src)
        return _read_lambda(src)
    return _read_call_expr(src)


def _read_lambda(src):
    parameters = []
    tok = next_token(src)
    if tok != ":":
        while True:
            if not _is_identifier(tok):
                raise SyntaxError(f"'{tok}' is not a valid parameter name")
            parameters.append(tok)
            tok = next_token(src)
            if tok != ",":
                break
            tok = next_token(src)
    if tok != ":":
        raise SyntaxError(f"Expected ':' but got '{tok}'")
    body = _read_expr(src)
    return LambdaExpr(parameters, body)


def _read_call_expr(src):
    expr = _read_atom(src)
    while _peek(src) == "(":
        next_token(src)
        operands = []
        if _peek(src) == ")":
            next_token(src)
        else:
            while True:
                operands.append(_read_expr(src))
                tok = next_token(src)
                if tok == ")":
                    break
                if tok != ",":
                    raise SyntaxError(f"Expected ',' or ')' but got '{tok}'")
        expr = CallExpr(expr, operands)
    return expr


def _read_atom(src):
    tok = next_token(src)
    if tok == "(":
        expr = _read_expr(src)
        closing = next_token(src)
        if closing != ")":
            raise SyntaxError(f"Expected ')' but got '{closing}'")
        return expr
    if isinstance(tok, (int, float)):
        return Literal(tok)
    if _is_identifier(tok):
        return Name(tok)
    raise SyntaxError(f"Unexpected token '{tok}'")


def read(s: str):
    """Tokenize a string and parse exactly one expression from it."""
    src = Buffer(tokenize(s))
    expr = _read_expr(src)
    if src.has_more():
        raise SyntaxError(f"Unexpected token '{src.current()}'")
    return expr
