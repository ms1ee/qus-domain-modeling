"""Lexical analysis and syntax analysis for PyCombinator."""

from src.buffer import Buffer
from src.expr import Literal, Name, CallExpr, LambdaExpr

DELIMITERS = "(),:"
DIGITS = "0123456789"
KEYWORD_LAMBDA = "lambda"

# Infix operators and the built-in functions they call.
ADDITIVE_OPERATORS = {"+": "add", "-": "sub"}
MULTIPLICATIVE_OPERATORS = {"*": "mul", "/": "div", "//": "floordiv", "%": "mod"}


def _parse_numeral(text):
    """Convert numeral text to an int or float, raising SyntaxError if malformed."""
    if not text or any(ch not in DIGITS + ".eE+-" for ch in text):
        raise SyntaxError(f"'{text}' is not a numeral")
    if all(ch in DIGITS for ch in text):
        return int(text)
    try:
        return float(text)
    except ValueError:
        raise SyntaxError(f"'{text}' is not a numeral") from None


def _starts_numeral(s, i):
    """Return True if a numeral begins at position i of s."""
    c = s[i]
    if c in DIGITS:
        return True
    return c == "." and i + 1 < len(s) and s[i + 1] in DIGITS


def _scan_numeral(s, start):
    """Scan a numeral beginning at start. Returns (value, end_index)."""
    n = len(s)
    j = start
    while j < n and s[j] in DIGITS:
        j += 1
    if j < n and s[j] == ".":
        j += 1
        while j < n and s[j] in DIGITS:
            j += 1
    if j < n and s[j] in "eE":
        j += 1
        if j < n and s[j] in "+-":
            j += 1
        while j < n and s[j] in DIGITS:
            j += 1
    # Consume trailing garbage so that it is reported as a malformed numeral.
    while j < n and (s[j].isalnum() or s[j] in "_."):
        j += 1
    return _parse_numeral(s[start:j]), j


def _ends_operand(prev):
    """Return True if the previous token can end an operand (so a following sign is binary)."""
    if prev is None:
        return False
    if isinstance(prev, (int, float)):
        return True
    if prev == ")":
        return True
    return isinstance(prev, str) and prev.isidentifier() and prev != KEYWORD_LAMBDA


def tokenize(s):
    """Split a string into tokens.

    Numeral tokens are returned as Python numbers; every other token is a str.
    Whitespace is skipped.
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
        if c in "+-" and i + 1 < n and _starts_numeral(s, i + 1) \
                and not _ends_operand(tokens[-1] if tokens else None):
            value, i = _scan_numeral(s, i + 1)
            tokens.append(-value if c == "-" else value)
            continue
        if _starts_numeral(s, i):
            value, i = _scan_numeral(s, i)
            tokens.append(value)
            continue
        if c.isalpha() or c == "_":
            j = i
            while j < n and (s[j].isalnum() or s[j] == "_"):
                j += 1
            tokens.append(s[i:j])
            i = j
            continue
        if s.startswith("**", i) or s.startswith("//", i):
            tokens.append(s[i:i + 2])
            i += 2
            continue
        if c in "+-*/%":
            tokens.append(c)
            i += 1
            continue
        raise SyntaxError(f"'{c}' is not a token")
    return tokens


def next_token(src):
    """Consume and return the next token from the buffer.

    Raises SyntaxError("Incomplete expression") if no tokens remain.
    """
    if not src.has_more():
        raise SyntaxError("Incomplete expression")
    return src.pop()


def _is_number(tok):
    return isinstance(tok, (int, float))


def _is_name(tok):
    return isinstance(tok, str) and tok.isidentifier() and tok != KEYWORD_LAMBDA


def _peek_operator(src, table):
    """Return the current token if it is an operator in table, else None."""
    cur = src.current()
    if isinstance(cur, str) and cur in table:
        return cur
    return None


def _expect(src, expected):
    tok = next_token(src)
    if tok != expected:
        raise SyntaxError(f"Expected '{expected}' but got '{tok}'")


def _read_lambda(src):
    """Read the parameters and body of a lambda expression; 'lambda' is already consumed."""
    parameters = []
    if src.current() == ":":
        src.pop()
    else:
        while True:
            tok = next_token(src)
            if not _is_name(tok):
                raise SyntaxError(f"Invalid parameter '{tok}'")
            if tok in parameters:
                raise SyntaxError(f"Duplicate parameter '{tok}'")
            parameters.append(tok)
            nxt = next_token(src)
            if nxt == ":":
                break
            if nxt != ",":
                raise SyntaxError(f"Expected ',' or ':' but got '{nxt}'")
    body = read_expr(src)
    return LambdaExpr(parameters, body)


def _read_operands(src):
    """Read call operands up to and including the closing parenthesis."""
    operands = []
    if src.current() == ")":
        src.pop()
        return operands
    while True:
        operands.append(read_expr(src))
        tok = next_token(src)
        if tok == ")":
            return operands
        if tok != ",":
            raise SyntaxError(f"Expected ',' or ')' but got '{tok}'")


def _read_primary(src):
    """Read a literal, name, parenthesized expression, or lambda, with call suffixes."""
    tok = next_token(src)
    if _is_number(tok):
        expr = Literal(tok)
    elif tok == KEYWORD_LAMBDA:
        return _read_lambda(src)
    elif tok == "(":
        expr = read_expr(src)
        _expect(src, ")")
    elif _is_name(tok):
        expr = Name(tok)
    else:
        raise SyntaxError(f"Unexpected token '{tok}'")

    while src.current() == "(":
        src.pop()
        operands = _read_operands(src)
        expr = CallExpr(expr, operands)
    return expr


def _read_power(src):
    base = _read_primary(src)
    if src.current() == "**":
        src.pop()
        exponent = _read_unary(src)
        return CallExpr(Name("pow"), [base, exponent])
    return base


def _read_unary(src):
    cur = src.current()
    if cur == "-":
        src.pop()
        return CallExpr(Name("neg"), [_read_unary(src)])
    if cur == "+":
        src.pop()
        return _read_unary(src)
    return _read_power(src)


def _read_term(src):
    left = _read_unary(src)
    op = _peek_operator(src, MULTIPLICATIVE_OPERATORS)
    while op is not None:
        src.pop()
        right = _read_unary(src)
        left = CallExpr(Name(MULTIPLICATIVE_OPERATORS[op]), [left, right])
        op = _peek_operator(src, MULTIPLICATIVE_OPERATORS)
    return left


def _read_additive(src):
    left = _read_term(src)
    op = _peek_operator(src, ADDITIVE_OPERATORS)
    while op is not None:
        src.pop()
        right = _read_term(src)
        left = CallExpr(Name(ADDITIVE_OPERATORS[op]), [left, right])
        op = _peek_operator(src, ADDITIVE_OPERATORS)
    return left


def read_expr(src):
    """Parse one expression from the buffer."""
    return _read_additive(src)


def read(s):
    """Tokenize the string and parse exactly one expression from it."""
    src = Buffer(tokenize(s))
    if not src.has_more():
        raise SyntaxError("Incomplete expression")
    expr = read_expr(src)
    if src.has_more():
        raise SyntaxError(f"Unexpected token '{src.current()}' after expression")
    return expr
