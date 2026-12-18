"""Lexical analyzer and parser for PyCombinator."""
import re

from src.buffer import Buffer
from src.expr import CallExpr, Expr, LambdaExpr, Literal, Name

DELIMITERS = ('(', ')', ',', ':')
KEYWORDS = ('lambda',)
_NUMERAL_RE = re.compile(r'[+-]?(\d+\.?\d*|\.\d+)([eE][+-]?\d+)?')
# tokens after which a leading sign starts a numeral rather than being an error
_SIGN_CONTEXT = ('(', ',', ':', 'lambda')


def _is_ident_start(ch):
    return ch == '_' or ('a' <= ch <= 'z') or ('A' <= ch <= 'Z')


def _is_ident_char(ch):
    return _is_ident_start(ch) or ('0' <= ch <= '9')


def _is_digit(ch):
    return '0' <= ch <= '9'


def tokenize(s):
    """Convert a string into a list of tokens.

    Numeral tokens are Python numbers (int or float); every other token is a str.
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
        if _is_ident_start(c):
            j = i + 1
            while j < n and _is_ident_char(s[j]):
                j += 1
            tokens.append(s[i:j])
            i = j
            continue

        prev = tokens[-1] if tokens else None
        prev_ok = prev is None or (isinstance(prev, str) and prev in _SIGN_CONTEXT)
        is_sign = (
            c in '+-'
            and prev_ok
            and i + 1 < n
            and (_is_digit(s[i + 1])
                 or (s[i + 1] == '.' and i + 2 < n and _is_digit(s[i + 2])))
        )
        if is_sign or _is_digit(c) or (c == '.' and i + 1 < n and _is_digit(s[i + 1])):
            j = i + 1 if is_sign else i
            while j < n and _is_digit(s[j]):
                j += 1
            if j < n and s[j] == '.':
                j += 1
                while j < n and _is_digit(s[j]):
                    j += 1
            if j < n and s[j] in 'eE':
                k = j + 1
                if k < n and s[k] in '+-':
                    k += 1
                if k < n and _is_digit(s[k]):
                    while k < n and _is_digit(s[k]):
                        k += 1
                    j = k
            # absorb any malformed trailing characters so they are reported
            while j < n and (_is_ident_char(s[j]) or s[j] == '.'):
                j += 1
            text = s[i:j]
            if not _NUMERAL_RE.fullmatch(text):
                raise SyntaxError(f"'{text}' is not a numeral")
            if '.' in text or 'e' in text or 'E' in text:
                tokens.append(float(text))
            else:
                tokens.append(int(text))
            i = j
            continue
        raise SyntaxError(f"'{c}' is not a token")
    return tokens


def next_token(src: Buffer):
    """Consume and return the next token of the buffer."""
    if not src.has_more():
        raise SyntaxError("Incomplete expression")
    return src.pop()


def _is_name(token):
    return isinstance(token, str) and token not in DELIMITERS and token not in KEYWORDS


def _is_number(token):
    return isinstance(token, (int, float)) and not isinstance(token, bool)


def _unexpected(token):
    return SyntaxError(f"Unexpected token '{token}'")


def _parse_lambda(src: Buffer):
    """Parse the part after the 'lambda' keyword."""
    params = []
    if src.current() == ':':
        src.pop()
    else:
        while True:
            token = next_token(src)
            if not _is_name(token):
                raise _unexpected(token)
            if token in params:
                raise SyntaxError(f"Duplicate parameter '{token}'")
            params.append(token)
            token = next_token(src)
            if token == ':':
                break
            if token != ',':
                raise _unexpected(token)
    body = _parse_expr(src)
    return LambdaExpr(params, body)


def _parse_args(src: Buffer):
    """Parse call arguments; the opening '(' has already been consumed."""
    args = []
    if src.current() == ')':
        src.pop()
        return args
    while True:
        args.append(_parse_expr(src))
        token = next_token(src)
        if token == ')':
            return args
        if token != ',':
            raise _unexpected(token)


def _parse_expr(src: Buffer) -> Expr:
    token = next_token(src)
    if _is_number(token):
        expr = Literal(token)
    elif token == '(':
        expr = _parse_expr(src)
        closing = next_token(src)
        if closing != ')':
            raise _unexpected(closing)
    elif token == 'lambda':
        return _parse_lambda(src)
    elif _is_name(token):
        expr = Name(token)
    else:
        raise _unexpected(token)

    while src.current() == '(':
        src.pop()
        operands = _parse_args(src)
        expr = CallExpr(expr, operands)
    return expr


def read(s: str) -> Expr:
    """Tokenize the string and parse exactly one expression from it."""
    tokens = tokenize(s)
    src = Buffer(tokens)
    expr = _parse_expr(src)
    if src.has_more():
        raise SyntaxError(f"Unexpected token '{src.current()}' after expression")
    return expr
