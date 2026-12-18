"""Lexical analysis (tokenize) and syntax analysis (parse) for PyCombinator."""

from src.buffer import Buffer
from src.expr import Literal, Name, CallExpr, LambdaExpr

_DELIMITERS = "(),:"


def _parse_numeral(text):
    """Convert numeral text to a Python int or float, or raise SyntaxError."""
    if "_" in text:
        raise SyntaxError(f"'{text}' is not a numeral")
    try:
        return int(text)
    except ValueError:
        pass
    try:
        return float(text)
    except ValueError:
        raise SyntaxError(f"'{text}' is not a numeral")


def tokenize(s):
    """Split a string into tokens.

    Numerals become Python numbers (optionally signed); every other token is a str.
    """
    tokens = []
    i = 0
    n = len(s)
    while i < n:
        c = s[i]
        if c.isspace():
            i += 1
            continue
        if c in _DELIMITERS:
            tokens.append(c)
            i += 1
            continue

        # Numeral, possibly with a leading sign.
        k = i + 1 if c in "+-" else i
        if k < n and (s[k].isdigit() or (s[k] == "." and k + 1 < n and s[k + 1].isdigit())):
            j = k
            while j < n:
                ch = s[j]
                if ch.isalnum() or ch in "._":
                    j += 1
                elif ch in "+-" and s[j - 1] in "eE":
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
    """Consume and return the next token from src.

    Raises SyntaxError("Incomplete expression") if no tokens remain.
    """
    if not src.has_more():
        raise SyntaxError("Incomplete expression")
    return src.pop()


def _is_numeral_token(tok):
    return isinstance(tok, (int, float)) and not isinstance(tok, bool)


def _is_name_token(tok):
    return (
        isinstance(tok, str)
        and tok != "lambda"
        and tok not in _DELIMITERS
        and (tok[0].isalpha() or tok[0] == "_")
    )


def _scan_lambda(src):
    """Parse the remainder of a lambda expression after the 'lambda' keyword."""
    parameters = []
    if src.current() == ":":
        src.pop()
    else:
        while True:
            tok = next_token(src)
            if not _is_name_token(tok):
                raise SyntaxError(f"Unexpected token '{tok}' in lambda parameters")
            parameters.append(tok)
            sep = next_token(src)
            if sep == ":":
                break
            if sep != ",":
                raise SyntaxError(f"Unexpected token '{sep}' in lambda parameters")
    body = _scan(src)
    return LambdaExpr(parameters, body)


def _scan(src):
    """Parse one expression from src."""
    tok = next_token(src)
    if tok == "lambda":
        return _scan_lambda(src)
    if _is_numeral_token(tok):
        expr = Literal(tok)
    elif tok == "(":
        expr = _scan(src)
        closing = next_token(src)
        if closing != ")":
            raise SyntaxError(f"Unexpected token '{closing}', expected ')'")
    elif _is_name_token(tok):
        expr = Name(tok)
    else:
        raise SyntaxError(f"Unexpected token '{tok}'")

    while src.current() == "(":
        src.pop()
        operands = []
        if src.current() == ")":
            src.pop()
        else:
            while True:
                operands.append(_scan(src))
                sep = next_token(src)
                if sep == ")":
                    break
                if sep != ",":
                    raise SyntaxError(f"Unexpected token '{sep}', expected ',' or ')'")
        expr = CallExpr(expr, operands)
    return expr


def read(s: str):
    """Tokenize s and parse exactly one expression from it."""
    src = Buffer(tokenize(s))
    if not src.has_more():
        raise SyntaxError("Incomplete expression")
    expr = _scan(src)
    if src.has_more():
        raise SyntaxError(f"Unexpected token '{src.current()}'")
    return expr
