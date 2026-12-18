"""Lexical analysis (tokenize) and syntax analysis (parsing) for PyCombinator."""

from src.buffer import Buffer
from src.expr import Literal, Name, CallExpr, LambdaExpr

_DELIMITERS = ("(", ")", ",", ":")
_KEYWORDS = ("lambda",)


def _is_numeral_token(tok):
    return isinstance(tok, (int, float)) and not isinstance(tok, bool)


def _is_name_token(tok):
    return isinstance(tok, str) and tok not in _DELIMITERS and tok not in _KEYWORDS


def _numeral_start(s, i):
    """Return True if the character at position i starts a numeral."""
    c = s[i]
    if c.isdigit():
        return True
    if c in "+-." and i + 1 < len(s):
        nxt = s[i + 1]
        return nxt.isdigit() or (c == "." and nxt == ".") or (c in "+-" and nxt == ".")
    return False


def _scan_numeral(s, i):
    """Scan a numeral starting at i; return the end index (exclusive)."""
    n = len(s)
    j = i + 1
    while j < n:
        c = s[j]
        if c.isalnum() or c in "._":
            j += 1
        elif c in "+-" and s[j - 1] in "eE":
            j += 1
        else:
            break
    return j


def tokenize(s):
    """Convert a source string into a list of tokens.

    Numeral tokens are returned as Python numbers (int or float);
    every other token is returned as a str.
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
        if _numeral_start(s, i):
            end = _scan_numeral(s, i)
            text = s[i:end]
            value = None
            if "_" not in text:
                try:
                    value = int(text)
                except ValueError:
                    try:
                        value = float(text)
                    except ValueError:
                        value = None
            if value is None:
                raise SyntaxError(f"'{text}' is not a numeral")
            tokens.append(value)
            i = end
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
    """Consume and return the next token from the buffer."""
    if not src.has_more():
        raise SyntaxError("Incomplete expression")
    return src.pop()


def _unexpected(tok):
    return SyntaxError(f"Unexpected token '{tok}'")


def _read_lambda(src):
    """Parse the remainder of a lambda expression after the 'lambda' keyword."""
    params = []
    tok = next_token(src)
    if tok != ":":
        while True:
            if not _is_name_token(tok):
                raise _unexpected(tok)
            params.append(tok)
            tok = next_token(src)
            if tok == ":":
                break
            if tok != ",":
                raise _unexpected(tok)
            tok = next_token(src)
    body = read_expr(src)
    return LambdaExpr(params, body)


def _read_operands(src):
    """Parse call operands after the opening '(' has been consumed."""
    operands = []
    if src.has_more() and src.current() == ")":
        src.pop()
        return operands
    while True:
        operands.append(read_expr(src))
        tok = next_token(src)
        if tok == ")":
            return operands
        if tok != ",":
            raise _unexpected(tok)


def read_expr(src: Buffer):
    """Parse one expression from the buffer."""
    tok = next_token(src)
    if _is_numeral_token(tok):
        expr = Literal(tok)
    elif tok == "lambda":
        expr = _read_lambda(src)
    elif tok == "(":
        expr = read_expr(src)
        closing = next_token(src)
        if closing != ")":
            raise _unexpected(closing)
    elif _is_name_token(tok):
        expr = Name(tok)
    else:
        raise _unexpected(tok)

    while src.has_more() and src.current() == "(":
        src.pop()
        operands = _read_operands(src)
        expr = CallExpr(expr, operands)
    return expr


def read(s: str):
    """Tokenize the string and parse exactly one expression from it."""
    buf = Buffer(tokenize(s))
    expr = read_expr(buf)
    if buf.has_more():
        raise _unexpected(buf.current())
    return expr
