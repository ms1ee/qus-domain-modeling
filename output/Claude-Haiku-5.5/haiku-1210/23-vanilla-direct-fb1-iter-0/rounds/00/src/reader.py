"""Lexical analysis and syntax analysis for PyCombinator."""
from src.buffer import Buffer
from src.expr import Literal, Name, CallExpr, LambdaExpr

DELIMITERS = ("(", ")", ",", ":")
KEYWORDS = ("lambda",)


def _is_digit(c):
    return "0" <= c <= "9"


def _parse_numeral(text):
    """Convert numeral text to an int or float, or raise SyntaxError."""
    try:
        return int(text)
    except ValueError:
        pass
    try:
        return float(text)
    except ValueError:
        raise SyntaxError(f"'{text}' is not a numeral")


def tokenize(s):
    """Split the string into tokens.

    Numeral tokens are returned as Python numbers; every other token is a str.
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
        if _is_digit(c) or (c == "-" and i + 1 < n and _is_digit(s[i + 1])):
            j = i + 1
            while j < n and (s[j].isalnum() or s[j] == "."):
                j += 1
            tokens.append(_parse_numeral(s[i:j]))
            i = j
            continue
        if c.isalpha() or c == "_":
            j = i + 1
            while j < n and (s[j].isalnum() or s[j] == "_"):
                j += 1
            tokens.append(s[i:j])
            i = j
            continue
        raise SyntaxError(f"'{c}' is not a token")
    return tokens


def next_token(src: Buffer):
    """Consume and return the next token of the buffer.

    Raises SyntaxError("Incomplete expression") if no tokens remain.
    """
    if not src.has_more():
        raise SyntaxError("Incomplete expression")
    return src.pop()


def _is_name(tok):
    return (
        isinstance(tok, str)
        and tok not in DELIMITERS
        and tok not in KEYWORDS
        and len(tok) > 0
        and (tok[0].isalpha() or tok[0] == "_")
    )


def _expect(src, expected):
    tok = src.current()
    if tok is None:
        raise SyntaxError("Incomplete expression")
    if tok != expected:
        raise SyntaxError(f"Unexpected token '{tok}', expected '{expected}'")
    src.pop()


def _parse_lambda(src):
    params = []
    if src.current() != ":":
        while True:
            tok = next_token(src)
            if not _is_name(tok):
                raise SyntaxError(f"'{tok}' is not a valid parameter name")
            if tok in params:
                raise SyntaxError(f"Duplicate parameter name '{tok}'")
            params.append(tok)
            if src.current() == ",":
                src.pop()
                continue
            break
    _expect(src, ":")
    body = parse(src)
    return LambdaExpr(params, body)


def parse(src: Buffer):
    """Parse one expression from the buffer, consuming its tokens."""
    tok = next_token(src)
    if isinstance(tok, (int, float)):
        expr = Literal(tok)
    elif tok == "lambda":
        expr = _parse_lambda(src)
    elif tok == "(":
        expr = parse(src)
        _expect(src, ")")
    elif _is_name(tok):
        expr = Name(tok)
    else:
        raise SyntaxError(f"Unexpected token '{tok}'")

    # Call expressions: postfix application of parenthesized operands.
    while src.current() == "(":
        src.pop()
        operands = []
        if src.current() != ")":
            operands.append(parse(src))
            while src.current() == ",":
                src.pop()
                operands.append(parse(src))
        _expect(src, ")")
        expr = CallExpr(expr, operands)
    return expr


def read(s: str):
    """Tokenize the string and parse exactly one expression from it."""
    src = Buffer(tokenize(s))
    expr = parse(src)
    if src.has_more():
        raise SyntaxError(f"Unexpected token '{src.current()}'")
    return expr
