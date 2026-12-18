"""Lexical analysis (tokenize) and syntax analysis (parse) for PyCombinator."""
import re

from src.buffer import Buffer
from src.expr import CallExpr, Expr, LambdaExpr, Literal, Name

DELIMITERS = "(),:"
KEYWORD_LAMBDA = "lambda"
_NUMERAL_RE = re.compile(r"-?[0-9]+(\.[0-9]+)?")


def _parse_numeral(word):
    """Convert a numeral text into a Python int or float."""
    if not _NUMERAL_RE.fullmatch(word):
        raise SyntaxError(f"'{word}' is not a numeral")
    if "." in word:
        return float(word)
    return int(word)


def tokenize(s):
    """Split the source string into tokens.

    Numerals become Python numbers; every other token is a str.
    Whitespace is skipped.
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
        elif c == "-" or "0" <= c <= "9":
            j = i + 1
            while j < n and not s[j].isspace() and s[j] not in DELIMITERS:
                j += 1
            tokens.append(_parse_numeral(s[i:j]))
            i = j
        elif c == "_" or c.isalpha():
            j = i + 1
            while j < n and (s[j] == "_" or s[j].isalnum()):
                j += 1
            tokens.append(s[i:j])
            i = j
        else:
            raise SyntaxError(f"'{c}' is not a token")
    return tokens


def next_token(src: Buffer):
    """Consume and return the next token of the buffer.

    Raises SyntaxError("Incomplete expression") if no token remains.
    """
    if src.current() is None:
        raise SyntaxError("Incomplete expression")
    return src.pop()


def _is_number(tok):
    return isinstance(tok, (int, float)) and not isinstance(tok, bool)


def _is_name(tok):
    return (
        isinstance(tok, str)
        and len(tok) > 0
        and (tok[0] == "_" or tok[0].isalpha())
        and tok != KEYWORD_LAMBDA
    )


def _parse_expr(src: Buffer) -> Expr:
    tok = next_token(src)
    if isinstance(tok, str) and tok == KEYWORD_LAMBDA:
        expr = _parse_lambda(src)
    elif _is_number(tok):
        expr = Literal(tok)
    elif _is_name(tok):
        expr = Name(tok)
    elif tok == "(":
        expr = _parse_expr(src)
        closing = next_token(src)
        if closing != ")":
            raise SyntaxError(f"Expected ')' but got '{closing}'")
    else:
        raise SyntaxError(f"Unexpected token '{tok}'")

    # Postfix call expressions: expr(args...), possibly chained.
    while src.current() == "(":
        src.pop()
        operands = _parse_args(src)
        expr = CallExpr(expr, operands)
    return expr


def _parse_args(src: Buffer):
    """Parse call arguments after an opening parenthesis has been consumed."""
    operands = []
    if src.current() == ")":
        src.pop()
        return operands
    while True:
        operands.append(_parse_expr(src))
        tok = next_token(src)
        if tok == ")":
            return operands
        if tok == ",":
            continue
        raise SyntaxError(f"Expected ',' or ')' but got '{tok}'")


def _parse_lambda(src: Buffer) -> Expr:
    """Parse 'lambda [params]: body' after the keyword has been consumed."""
    params = []
    tok = next_token(src)
    if tok != ":":
        while True:
            if not _is_name(tok):
                raise SyntaxError(f"'{tok}' is not a valid parameter name")
            if tok in params:
                raise SyntaxError(f"Duplicate parameter name '{tok}'")
            params.append(tok)
            nxt = next_token(src)
            if nxt == ":":
                break
            if nxt != ",":
                raise SyntaxError(f"Expected ',' or ':' but got '{nxt}'")
            tok = next_token(src)
    body = _parse_expr(src)
    return LambdaExpr(params, body)


def read(s: str) -> Expr:
    """Tokenize the string and parse exactly one expression from it."""
    src = Buffer(tokenize(s))
    expr = _parse_expr(src)
    if src.current() is not None:
        raise SyntaxError(f"Unexpected token '{src.current()}' after expression")
    return expr
