"""Lexical analysis (tokenize) and syntax analysis (parse) for PyCombinator."""

from src.buffer import Buffer
from src.expr import Literal, Name, CallExpr, LambdaExpr

DELIMITERS = ("(", ")", ",", ":")
KEYWORDS = ("lambda",)
DIGITS = "0123456789"
OPERATOR_CHARS = "+-*/%<>=!&|^~"
MULTI_CHAR_OPERATORS = ("**", "//")
PREFIX_CHARS = "xXoObB"


def _is_ident_start(ch):
    return ch == "_" or ("a" <= ch <= "z") or ("A" <= ch <= "Z")


def _is_ident_char(ch):
    return _is_ident_start(ch) or ch in DIGITS


def _scan_numeral(s, start):
    """Scan a numeral starting at index start. Returns (text, end_index).

    Supports decimal integers, floating-point numbers with optional exponent,
    radix-prefixed integers (0x, 0o, 0b) and underscore digit separators.
    The scan is greedy: trailing identifier-like characters or dots are
    included so that malformed numerals such as "1.2.3" or "3abc" are reported
    as a whole.
    """
    n = len(s)
    # Radix-prefixed integers such as 0x1F, 0o17, 0b101.
    if s[start] == "0" and start + 1 < n and s[start + 1] in PREFIX_CHARS:
        j = start + 2
        while j < n and _is_ident_char(s[j]):
            j += 1
        return s[start:j], j

    j = start
    while j < n and (s[j] in DIGITS or s[j] == "_"):
        j += 1
    if j < n and s[j] == ".":
        j += 1
        while j < n and (s[j] in DIGITS or s[j] == "_"):
            j += 1
    if j < n and s[j] in "eE":
        k = j + 1
        if k < n and s[k] in "+-":
            k += 1
        if k < n and s[k] in DIGITS:
            while k < n and (s[k] in DIGITS or s[k] == "_"):
                k += 1
            j = k
    while j < n and (_is_ident_char(s[j]) or s[j] == "."):
        j += 1
    return s[start:j], j


def _to_number(text):
    try:
        return int(text)
    except ValueError:
        pass
    try:
        return int(text, 0)
    except ValueError:
        pass
    try:
        return float(text)
    except ValueError:
        raise SyntaxError(f"'{text}' is not a numeral")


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
        if ch in DIGITS or (ch == "." and i + 1 < n and s[i + 1] in DIGITS):
            text, i = _scan_numeral(s, i)
            tokens.append(_to_number(text))
            continue
        if ch in OPERATOR_CHARS:
            # Signed numeral such as -5 or +2.5 at the start of an operand.
            if ch in "+-" and i + 1 < n and (
                s[i + 1] in DIGITS
                or (s[i + 1] == "." and i + 2 < n and s[i + 2] in DIGITS)
            ) and (not tokens or tokens[-1] in ("(", ",", ":", "lambda")):
                text, i = _scan_numeral(s, i + 1)
                tokens.append(_to_number(ch + text))
                continue
            # Operator symbol treated as a name/operator token.
            for op in MULTI_CHAR_OPERATORS:
                if s.startswith(op, i):
                    tokens.append(op)
                    i += len(op)
                    break
            else:
                tokens.append(ch)
                i += 1
            continue
        if _is_ident_start(ch):
            j = i + 1
            while j < n and _is_ident_char(s[j]):
                j += 1
            tokens.append(s[i:j])
            i = j
            continue
        raise SyntaxError(f"'{ch}' is not a token")
    return tokens


def next_token(src: Buffer):
    """Consume and return the next token from the buffer."""
    return src.pop()


def _is_number(tok):
    return isinstance(tok, (int, float))


def _is_operator(tok):
    return isinstance(tok, str) and tok != "" and tok[0] in OPERATOR_CHARS


def _is_name(tok):
    return isinstance(tok, str) and tok not in DELIMITERS and tok not in KEYWORDS


def _peek_after_current(src):
    """Return the token after the current one, or None."""
    idx = src.index + 1
    if idx < len(src.tokens):
        return src.tokens[idx]
    return None


def _expect(src, delim):
    tok = next_token(src)
    if tok != delim:
        raise SyntaxError(f"Expected '{delim}' but found '{tok}'")


def _expect_name(src):
    tok = next_token(src)
    if not _is_name(tok) or _is_operator(tok):
        raise SyntaxError(f"'{tok}' is not a valid name")
    return tok


def _read_primary(src):
    tok = next_token(src)
    if _is_number(tok):
        return Literal(tok)
    if tok == "(":
        expr = _read_expr(src)
        _expect(src, ")")
        return expr
    if _is_name(tok):
        # An operator symbol is only a valid operand when used as a prefix call, e.g. *(2, 3).
        if _is_operator(tok) and src.current() != "(":
            raise SyntaxError(f"'{tok}' is not expected here")
        return Name(tok)
    raise SyntaxError(f"'{tok}' is not expected here")


def _read_call(src):
    expr = _read_primary(src)
    while src.current() == "(":
        next_token(src)
        operands = []
        if src.current() != ")":
            while True:
                operands.append(_read_expr(src))
                if src.current() == ",":
                    next_token(src)
                    continue
                break
        _expect(src, ")")
        expr = CallExpr(expr, operands)
    return expr


def _read_power(src):
    base = _read_call(src)
    if src.current() == "**":
        next_token(src)
        exponent = _read_unary(src)
        return CallExpr(Name("**"), [base, exponent])
    return base


def _read_unary(src):
    tok = src.current()
    if tok in ("+", "-") and _peek_after_current(src) != "(":
        next_token(src)
        return CallExpr(Name(tok), [_read_unary(src)])
    return _read_power(src)


def _read_term(src):
    left = _read_unary(src)
    while src.current() in ("*", "/", "//", "%"):
        op = next_token(src)
        right = _read_unary(src)
        left = CallExpr(Name(op), [left, right])
    return left


def _read_sum(src):
    left = _read_term(src)
    while src.current() in ("+", "-"):
        op = next_token(src)
        right = _read_term(src)
        left = CallExpr(Name(op), [left, right])
    return left


def _read_lambda(src):
    next_token(src)  # consume 'lambda'
    params = []
    if src.current() != ":":
        while True:
            name = _expect_name(src)
            if name in params:
                raise SyntaxError(f"Duplicate parameter '{name}'")
            params.append(name)
            if src.current() == ",":
                next_token(src)
                continue
            break
    _expect(src, ":")
    body = _read_expr(src)
    return LambdaExpr(params, body)


def _read_expr(src):
    tok = src.current()
    if tok is None:
        raise SyntaxError("Incomplete expression")
    if tok == "lambda":
        return _read_lambda(src)
    return _read_sum(src)


def read(s: str):
    """Tokenize the string and parse exactly one expression from it."""
    src = Buffer(tokenize(s))
    expr = _read_expr(src)
    if src.has_more():
        raise SyntaxError(f"'{src.current()}' is not expected here")
    return expr


from src.buffer import Buffer  # noqa: E402  (kept for interface clarity)
