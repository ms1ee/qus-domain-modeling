"""Lexical analysis (tokenize) and syntax analysis (parse) for PyCombinator."""

from src.buffer import Buffer
from src.expr import CallExpr, Expr, LambdaExpr, Literal, Name

WHITESPACE = " \t\n\r\f\v"
DELIMITERS = "(),:"
DIGITS = "0123456789"
LETTERS = "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ"
IDENT_START = LETTERS + "_"
IDENT_PART = IDENT_START + DIGITS
NUMERAL_PART = LETTERS + DIGITS + "."
KEYWORD_LAMBDA = "lambda"

# operator token -> (built-in function name, precedence, right associative)
BINARY_OPS = {
    "+": ("add", 1, False),
    "-": ("sub", 1, False),
    "*": ("mul", 2, False),
    "/": ("truediv", 2, False),
    "//": ("floordiv", 2, False),
    "%": ("mod", 2, False),
    "**": ("pow", 3, True),
}
OPERATOR_TOKENS = set(BINARY_OPS.keys())


def _skip_whitespace(src):
    while src.current() is not None and src.current() in WHITESPACE:
        src.pop()


def _parse_numeral(text):
    if all(ch in DIGITS for ch in text):
        return int(text)
    try:
        return float(text)
    except ValueError:
        raise SyntaxError(f"'{text}' is not a numeral")


def _numeral_start(src, offset):
    ch = src.peek(offset)
    if ch is None:
        return False
    if ch in DIGITS:
        return True
    if ch == ".":
        nxt = src.peek(offset + 1)
        return nxt is not None and nxt in DIGITS
    return False


def _is_unary_context(src):
    """True if the sign at the cursor cannot be a binary operator."""
    i = src.index - 1
    while i >= 0 and src.items[i] in WHITESPACE:
        i -= 1
    if i < 0:
        return True
    prev = src.items[i]
    return not (prev in IDENT_PART or prev in NUMERAL_PART or prev == ")")


def _scan_numeral(src):
    chars = []
    while True:
        cur = src.current()
        if cur is None:
            break
        if cur in NUMERAL_PART:
            chars.append(src.pop())
            continue
        nxt = src.peek(1)
        if (
            cur in "+-"
            and len(chars) >= 2
            and chars[-1] in "eE"
            and (chars[-2] in DIGITS or chars[-2] == ".")
            and nxt is not None
            and nxt in DIGITS
        ):
            chars.append(src.pop())
            continue
        break
    return "".join(chars)


def next_token(src: Buffer):
    """Read one token from a character Buffer.

    Numerals are returned as Python numbers, every other token as str.
    Returns None when the buffer is exhausted.
    """
    _skip_whitespace(src)
    c = src.current()
    if c is None:
        return None
    if c in DELIMITERS:
        return src.pop()
    if c in "+-" and _numeral_start(src, 1) and _is_unary_context(src):
        src.pop()
        value = _parse_numeral(_scan_numeral(src))
        return value if c == "+" else -value
    if _numeral_start(src, 0):
        return _parse_numeral(_scan_numeral(src))
    if c in IDENT_START:
        chars = []
        while src.current() is not None and src.current() in IDENT_PART:
            chars.append(src.pop())
        return "".join(chars)
    if c in "+-%":
        return src.pop()
    if c in "*/":
        src.pop()
        if src.current() == c:
            src.pop()
            return c + c
        return c
    raise SyntaxError(f"'{c}' is not a token")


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
    return (
        isinstance(tok, str)
        and tok not in DELIMITERS
        and tok != KEYWORD_LAMBDA
        and tok not in OPERATOR_TOKENS
    )


def _expect(src, expected):
    cur = src.current()
    if cur is None:
        raise SyntaxError("Incomplete expression")
    if cur != expected:
        raise SyntaxError(f"Expected '{expected}' but got '{cur}'")
    src.pop()


def _parse_operands(src):
    """Parse call operands; the opening '(' has already been consumed."""
    operands = []
    if src.current() == ")":
        src.pop()
        return operands
    while True:
        operands.append(_parse_expr(src))
        cur = src.current()
        if cur is None:
            raise SyntaxError("Incomplete expression")
        if cur == ",":
            src.pop()
            continue
        if cur == ")":
            src.pop()
            return operands
        raise SyntaxError(f"Unexpected token '{cur}'")


def _parse_lambda(src):
    src.pop()  # 'lambda'
    params = []
    if src.current() is None:
        raise SyntaxError("Incomplete expression")
    if src.current() != ":":
        while True:
            tok = src.current()
            if tok is None:
                raise SyntaxError("Incomplete expression")
            if not _is_name(tok):
                raise SyntaxError(f"'{tok}' is not a valid parameter name")
            if tok in params:
                raise SyntaxError(f"Duplicate parameter '{tok}'")
            src.pop()
            params.append(tok)
            cur = src.current()
            if cur == ",":
                src.pop()
                continue
            break
    _expect(src, ":")
    body = _parse_expr(src)
    return LambdaExpr(params, body)


def _parse_atom(src):
    tok = src.current()
    if tok is None:
        raise SyntaxError("Incomplete expression")
    if isinstance(tok, (int, float)):
        src.pop()
        return Literal(tok)
    if tok == "(":
        src.pop()
        expr = _parse_expr(src)
        _expect(src, ")")
        return expr
    if tok == KEYWORD_LAMBDA:
        return _parse_lambda(src)
    if isinstance(tok, str) and tok in OPERATOR_TOKENS:
        src.pop()
        return Name(BINARY_OPS[tok][0])
    if _is_name(tok):
        src.pop()
        return Name(tok)
    raise SyntaxError(f"Unexpected token '{tok}'")


def _parse_postfix(src):
    expr = _parse_atom(src)
    while src.current() == "(":
        src.pop()
        operands = _parse_operands(src)
        expr = CallExpr(expr, operands)
    return expr


def _parse_unary(src):
    tok = src.current()
    if tok is None:
        raise SyntaxError("Incomplete expression")
    if tok in ("+", "-") and src.peek(1) != "(":
        src.pop()
        operand = _parse_unary(src)
        # unary minus is subtraction from zero-argument form; unary plus is identity
        name = "sub" if tok == "-" else "add"
        return CallExpr(Name(name), [operand])
    return _parse_postfix(src)


def _parse_binary(src, min_prec):
    left = _parse_unary(src)
    while True:
        op = src.current()
        if not isinstance(op, str) or op not in BINARY_OPS:
            break
        name, prec, right_assoc = BINARY_OPS[op]
        if prec < min_prec:
            break
        src.pop()
        right = _parse_binary(src, prec if right_assoc else prec + 1)
        left = CallExpr(Name(name), [left, right])
    return left


def _parse_expr(src):
    return _parse_binary(src, 1)


def read(s: str) -> Expr:
    """Tokenize the string and parse exactly one expression from it."""
    src = Buffer(tokenize(s))
    if not src.has_more():
        raise SyntaxError("Incomplete expression")
    expr = _parse_expr(src)
    if src.has_more():
        raise SyntaxError(f"Unexpected token '{src.current()}' after expression")
    return expr
