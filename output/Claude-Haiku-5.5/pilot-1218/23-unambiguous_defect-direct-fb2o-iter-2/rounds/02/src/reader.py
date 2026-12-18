"""Lexical analysis (tokenize) and syntax analysis (parse) for PyCombinator."""

from src.buffer import Buffer
from src.expr import Literal, Name, CallExpr, LambdaExpr

_WHITESPACE = " \t\r\n\f\v"
_DELIMITERS = "(),:"
_KEYWORDS = ("lambda",)
_SYMBOL_CHARS = "+-*/%"
_BINARY_PRECEDENCE = {"+": 1, "-": 1, "*": 2, "/": 2, "//": 2, "%": 2, "**": 3}


def _is_numeral_char(c):
    return c.isascii() and (c.isalnum() or c in "._")


def _is_identifier_start(c):
    return c.isascii() and (c.isalpha() or c == "_")


def _is_identifier_char(c):
    return c.isascii() and (c.isalnum() or c == "_")


def _peek(src, k):
    idx = src.index + k
    if idx < len(src.text):
        return src.text[idx]
    return None


def _is_numeral_start(c):
    return c is not None and c.isascii() and (c.isdigit() or c == ".")


def _read_numeral(src):
    """Read a numeral chunk and convert it to a Python number."""
    chars = []
    while True:
        c = src.current()
        if c is not None and _is_numeral_char(c):
            chars.append(src.pop())
        elif c in ("+", "-") and chars and chars[-1] in "eE" \
                and not "".join(chars).lower().startswith("0x"):
            # Exponent sign such as 1e-5
            chars.append(src.pop())
        else:
            break
    text = "".join(chars)
    try:
        return int(text, 0)
    except ValueError:
        pass
    try:
        return int(text)
    except ValueError:
        pass
    try:
        return float(text)
    except ValueError:
        raise SyntaxError(f"'{text}' is not a numeral")


def _ends_operand(tok):
    """Return True if the previous token can end an operand (so a sign is binary)."""
    if isinstance(tok, (int, float)):
        return True
    if isinstance(tok, str):
        if tok == ")":
            return True
        if tok in _KEYWORDS or tok in _DELIMITERS:
            return False
        return tok[0].isalpha() or tok[0] == "_"
    return False


def _scan(src):
    """Scan one token from the buffer (no bookkeeping)."""
    while True:
        c = src.current()
        if c is None:
            return None
        if c in _WHITESPACE:
            src.pop()
        else:
            break

    if c in _DELIMITERS:
        return src.pop()

    if _is_numeral_start(c):
        return _read_numeral(src)

    if _is_identifier_start(c):
        chars = []
        while src.current() is not None and _is_identifier_char(src.current()):
            chars.append(src.pop())
        return "".join(chars)

    if c in _SYMBOL_CHARS:
        if c in "+-" and not _ends_operand(getattr(src, "last", None)):
            if _is_numeral_start(_peek(src, 1)):
                src.pop()
                value = _read_numeral(src)
                return -value if c == "-" else value
        if c in "*/" and _peek(src, 1) == c:
            src.pop()
            src.pop()
            return c + c
        return src.pop()

    raise SyntaxError(f"'{c}' is not a token")


def next_token(src: Buffer):
    """Return the next token from the buffer, or None at end of input.

    Numerals are returned as Python numbers, every other token as str.
    """
    tok = _scan(src)
    src.last = tok
    return tok


def tokenize(s: str) -> list:
    """Convert a string into a list of tokens."""
    src = Buffer(s)
    tokens = []
    while True:
        tok = next_token(src)
        if tok is None:
            break
        tokens.append(tok)
    return tokens


def _is_name(tok):
    return isinstance(tok, str) and tok not in _DELIMITERS and tok not in _KEYWORDS


def _is_number(tok):
    return isinstance(tok, (int, float))


def _expect(tokens, i, delimiter):
    if i >= len(tokens):
        raise SyntaxError("Incomplete expression")
    if tokens[i] != delimiter:
        raise SyntaxError(f"Expected '{delimiter}' but got '{tokens[i]}'")
    return i + 1


def _parse_expr(tokens, i):
    """Parse one expression starting at index i; return (expr, next_index)."""
    return _parse_binary(tokens, i, 0)


def _parse_binary(tokens, i, min_prec):
    """Precedence-climbing parser for infix operators."""
    n = len(tokens)
    left, i = _parse_primary(tokens, i)
    while i < n and isinstance(tokens[i], str) and tokens[i] in _BINARY_PRECEDENCE:
        op = tokens[i]
        prec = _BINARY_PRECEDENCE[op]
        if prec < min_prec:
            break
        i += 1
        next_min = prec if op == "**" else prec + 1
        right, i = _parse_binary(tokens, i, next_min)
        left = CallExpr(Name(op), [left, right])
    return left, i


def _parse_primary(tokens, i):
    """Parse a primary expression with optional call postfixes."""
    n = len(tokens)
    if i >= n:
        raise SyntaxError("Incomplete expression")
    tok = tokens[i]

    if tok == "lambda":
        return _parse_lambda(tokens, i + 1)

    if _is_number(tok):
        expr = Literal(tok)
        i += 1
    elif isinstance(tok, str) and tok in ("+", "-") and i + 1 < n and tokens[i + 1] != "(":
        # Prefix (unary) operator applied to an operand.
        operand, i = _parse_binary(tokens, i + 1, 3)
        return CallExpr(Name(tok), [operand]), i
    elif _is_name(tok):
        expr = Name(tok)
        i += 1
    elif tok == "(":
        expr, i = _parse_expr(tokens, i + 1)
        i = _expect(tokens, i, ")")
    else:
        raise SyntaxError(f"Unexpected token '{tok}'")

    # Call expressions: primary followed by one or more argument lists.
    while i < n and tokens[i] == "(":
        operands, i = _parse_operands(tokens, i + 1)
        expr = CallExpr(expr, operands)
    return expr, i


def _parse_operands(tokens, i):
    """Parse call arguments after an opening parenthesis."""
    n = len(tokens)
    operands = []
    if i < n and tokens[i] == ")":
        return operands, i + 1
    while True:
        expr, i = _parse_expr(tokens, i)
        operands.append(expr)
        if i >= n:
            raise SyntaxError("Incomplete expression")
        if tokens[i] == ",":
            i += 1
            continue
        if tokens[i] == ")":
            return operands, i + 1
        raise SyntaxError(f"Unexpected token '{tokens[i]}'")


def _parse_lambda(tokens, i):
    """Parse 'lambda [params]: body' after the 'lambda' keyword."""
    n = len(tokens)
    parameters = []
    if i < n and _is_name(tokens[i]):
        while True:
            parameters.append(tokens[i])
            i += 1
            if i < n and tokens[i] == ",":
                i += 1
                if i >= n:
                    raise SyntaxError("Incomplete expression")
                if not _is_name(tokens[i]):
                    raise SyntaxError(
                        f"Expected parameter name but got '{tokens[i]}'")
                continue
            break
    i = _expect(tokens, i, ":")
    body, i = _parse_expr(tokens, i)
    return LambdaExpr(parameters, body), i


def read(s: str):
    """Tokenize the string and parse exactly one expression from it."""
    tokens = tokenize(s)
    if not tokens:
        raise SyntaxError("Incomplete expression")
    expr, i = _parse_expr(tokens, 0)
    if i != len(tokens):
        raise SyntaxError(f"Unexpected token '{tokens[i]}'")
    return expr
