"""Lexical analysis (tokenize) and syntax analysis (parsing) of PyCombinator code."""

from src.buffer import Buffer
from src.expr import Literal, Name, CallExpr, LambdaExpr

DELIMITERS = ("(", ")", ",", ":")
KEYWORDS = ("lambda",)
DIGITS = "0123456789"


def _parse_numeral(text):
    if "_" not in text:
        try:
            return int(text)
        except ValueError:
            pass
        try:
            return float(text)
        except ValueError:
            pass
    raise SyntaxError(f"'{text}' is not a numeral")


def tokenize(s):
    """Split a string into tokens.

    Numerals become Python numbers; every other token stays a str.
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
        if c in DIGITS or (c == "." and i + 1 < n and s[i + 1] in DIGITS):
            j = i
            while j < n:
                ch = s[j]
                if ch in "eE" and j + 1 < n and s[j + 1] in "+-":
                    j += 2
                    continue
                if ch.isalnum() or ch in "._":
                    j += 1
                else:
                    break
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
    """Consume and return the next token of the buffer."""
    if not src.has_more():
        raise SyntaxError("Incomplete expression")
    return src.pop()


def _is_number(tok):
    return isinstance(tok, (int, float))


def _is_identifier(tok):
    return (
        isinstance(tok, str)
        and tok not in DELIMITERS
        and tok not in KEYWORDS
        and len(tok) > 0
        and (tok[0].isalpha() or tok[0] == "_")
    )


def _expect(src, expected):
    tok = next_token(src)
    if tok != expected:
        raise SyntaxError(f"Expected '{expected}' but got '{tok}'")


def _parse_operands(src):
    """Parse call operands after '(' has been consumed, through the matching ')'."""
    operands = []
    if src.has_more() and src.current() == ")":
        src.pop()
        return operands
    while True:
        operands.append(_parse_expr(src))
        tok = next_token(src)
        if tok == ")":
            return operands
        if tok != ",":
            raise SyntaxError(f"Expected ',' or ')' but got '{tok}'")


def _parse_lambda(src):
    """Parse lambda parameters and body after the 'lambda' keyword."""
    parameters = []
    if src.has_more() and src.current() == ":":
        src.pop()
    else:
        while True:
            tok = next_token(src)
            if not _is_identifier(tok):
                raise SyntaxError(f"'{tok}' is not a valid parameter name")
            parameters.append(tok)
            nxt = next_token(src)
            if nxt == ":":
                break
            if nxt != ",":
                raise SyntaxError(f"Expected ',' or ':' but got '{nxt}'")
    body = _parse_expr(src)
    return LambdaExpr(parameters, body)


def _parse_expr(src):
    tok = next_token(src)
    if _is_number(tok):
        expr = Literal(tok)
    elif tok == "lambda":
        return _parse_lambda(src)
    elif tok == "(":
        expr = _parse_expr(src)
        _expect(src, ")")
    elif _is_identifier(tok):
        expr = Name(tok)
    else:
        raise SyntaxError(f"Unexpected token '{tok}'")
    while src.has_more() and src.current() == "(":
        src.pop()
        operands = _parse_operands(src)
        expr = CallExpr(expr, operands)
    return expr


def read(s: str):
    """Tokenize the string and parse exactly one expression from it."""
    src = Buffer(tokenize(s))
    expr = _parse_expr(src)
    if src.has_more():
        raise SyntaxError(
            f"Unexpected token '{src.current()}' after complete expression"
        )
    return expr
