"""Lexical analysis and parsing of PyCombinator source text."""

from src.buffer import Buffer
from src.expr import Literal, Name, CallExpr, LambdaExpr

DELIMITERS = ("(", ")", ",", ":")
KEYWORDS = ("lambda",)


def _is_ascii_alnum(ch):
    return ch.isascii() and ch.isalnum()


def _is_digit(ch):
    return "0" <= ch <= "9"


def _parse_numeral(text):
    try:
        return int(text)
    except ValueError:
        pass
    try:
        return float(text)
    except ValueError:
        raise SyntaxError("'%s' is not a numeral" % text)


def _scan_numeral(s, i):
    """Return the end index of the numeral starting at position i."""
    n = len(s)
    j = i
    if j < n and s[j] in "+-":
        j += 1
    while j < n:
        ch = s[j]
        if ch in "eE" and j + 1 < n and s[j + 1] in "+-":
            j += 2
            continue
        if _is_ascii_alnum(ch) or ch == ".":
            j += 1
            continue
        break
    return j


def tokenize(s):
    """Split source text into tokens.

    Numerals become Python numbers; every other token becomes a str.
    """
    tokens = []
    i = 0
    n = len(s)
    while i < n:
        ch = s[i]
        if ch.isspace():
            i += 1
        elif ch in DELIMITERS:
            tokens.append(ch)
            i += 1
        elif _is_digit(ch) or ch == ".":
            j = _scan_numeral(s, i)
            tokens.append(_parse_numeral(s[i:j]))
            i = j
        elif ch in "+-" and i + 1 < n and (_is_digit(s[i + 1]) or s[i + 1] == "."):
            j = _scan_numeral(s, i)
            tokens.append(_parse_numeral(s[i:j]))
            i = j
        elif (ch.isascii() and ch.isalpha()) or ch == "_":
            j = i
            while j < n and (_is_ascii_alnum(s[j]) or s[j] == "_"):
                j += 1
            tokens.append(s[i:j])
            i = j
        else:
            raise SyntaxError("'%s' is not a token" % ch)
    return tokens


def next_token(src):
    """Consume and return the next token of the buffer."""
    if not src.has_more():
        raise SyntaxError("Incomplete expression")
    return src.pop()


def _is_numeral(tok):
    return isinstance(tok, (int, float)) and not isinstance(tok, bool)


def _is_name(tok):
    return isinstance(tok, str) and tok.isidentifier() and tok not in KEYWORDS


def _unexpected(tok):
    return SyntaxError("Unexpected token '%s'" % (tok,))


def _read_primary(src):
    tok = next_token(src)
    if _is_numeral(tok):
        return Literal(tok)
    if tok == "(":
        expr = _read_expr(src)
        close = next_token(src)
        if close != ")":
            raise _unexpected(close)
        return expr
    if tok == "lambda":
        return _read_lambda(src)
    if _is_name(tok):
        return Name(tok)
    raise _unexpected(tok)


def _read_lambda(src):
    params = []
    tok = next_token(src)
    if tok == ":":
        return LambdaExpr([], _read_expr(src))
    while True:
        if not _is_name(tok):
            raise _unexpected(tok)
        if tok in params:
            raise SyntaxError("Duplicate parameter '%s'" % tok)
        params.append(tok)
        tok = next_token(src)
        if tok == ":":
            break
        if tok != ",":
            raise _unexpected(tok)
        tok = next_token(src)
    return LambdaExpr(params, _read_expr(src))


def _read_operands(src):
    """Read call operands; the opening '(' has already been consumed."""
    operands = []
    if src.has_more() and src.current() == ")":
        src.pop()
        return operands
    while True:
        operands.append(_read_expr(src))
        tok = next_token(src)
        if tok == ")":
            return operands
        if tok != ",":
            raise _unexpected(tok)


def _read_expr(src):
    expr = _read_primary(src)
    while src.has_more() and src.current() == "(":
        src.pop()
        operands = _read_operands(src)
        expr = CallExpr(expr, operands)
    return expr


def read(s):
    """Tokenize the string and parse exactly one expression from it."""
    src = Buffer(tokenize(s))
    expr = _read_expr(src)
    if src.has_more():
        raise _unexpected(src.current())
    return expr
