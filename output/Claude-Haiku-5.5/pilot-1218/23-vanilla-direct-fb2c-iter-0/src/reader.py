"""Lexical and syntactic analysis for PyCombinator source text."""

from src.buffer import Buffer
from src.expr import Literal, Name, CallExpr, LambdaExpr

DELIMITERS = {'(', ')', ',', ':'}
KEYWORDS = {'lambda'}


def _is_digit(ch):
    return ch is not None and '0' <= ch <= '9'


def _is_name_start(ch):
    return ch is not None and (ch.isalpha() or ch == '_')


def _is_name_part(ch):
    return ch is not None and (ch.isalnum() or ch == '_')


def _is_numeral_part(ch):
    return ch is not None and (ch.isalnum() or ch == '.')


def _starts_numeral(src):
    ch = src.current()
    nxt = src.peek()
    if _is_digit(ch):
        return True
    if ch == '-':
        if _is_digit(nxt):
            return True
        return nxt == '.' and _is_digit(src.peek(2))
    if ch == '.':
        return _is_digit(nxt)
    return False


def _skip_whitespace(src):
    while src.current() is not None and src.current().isspace():
        src.pop()


def _scan_numeral(src):
    """Scan the textual extent of a numeral, including malformed trailing text."""
    text = ''
    if src.current() == '-':
        text += src.pop()
    while _is_digit(src.current()):
        text += src.pop()
    if src.current() == '.':
        text += src.pop()
        while _is_digit(src.current()):
            text += src.pop()
    if src.current() in ('e', 'E'):
        nxt = src.peek()
        if _is_digit(nxt) or (nxt in ('+', '-') and _is_digit(src.peek(2))):
            text += src.pop()
            if src.current() in ('+', '-'):
                text += src.pop()
            while _is_digit(src.current()):
                text += src.pop()
    # Consume any remaining alphanumeric or '.' characters so that malformed
    # numerals are reported as a whole.
    while _is_numeral_part(src.current()):
        text += src.pop()
    return text


def _convert_numeral(text):
    try:
        return int(text)
    except ValueError:
        pass
    try:
        return float(text)
    except ValueError:
        raise SyntaxError(f"'{text}' is not a numeral")


def next_token(src):
    """Read the next token from the Buffer `src`.

    Numeral tokens are returned as Python numbers; every other token is a str.
    Returns None when the input is exhausted.
    """
    _skip_whitespace(src)
    ch = src.current()
    if ch is None:
        return None
    if ch in DELIMITERS:
        src.pop()
        return ch
    if _is_name_start(ch):
        text = ''
        while _is_name_part(src.current()):
            text += src.pop()
        return text
    if _starts_numeral(src):
        text = _scan_numeral(src)
        return _convert_numeral(text)
    raise SyntaxError(f"'{ch}' is not a token")


def tokenize(s):
    """Split the string `s` into a list of tokens."""
    src = Buffer(s)
    tokens = []
    while True:
        token = next_token(src)
        if token is None:
            break
        tokens.append(token)
    return tokens


class _TokenStream:
    def __init__(self, tokens):
        self.tokens = tokens
        self.index = 0

    def has_more(self):
        return self.index < len(self.tokens)

    def current(self):
        if self.has_more():
            return self.tokens[self.index]
        return None

    def pop(self):
        if not self.has_more():
            raise SyntaxError("Incomplete expression")
        token = self.tokens[self.index]
        self.index += 1
        return token


def _is_identifier(token):
    return (isinstance(token, str)
            and token not in DELIMITERS
            and token not in KEYWORDS)


def _expect(ts, symbol):
    if not ts.has_more():
        raise SyntaxError("Incomplete expression")
    token = ts.pop()
    if token != symbol:
        raise SyntaxError(f"Unexpected token '{token}', expected '{symbol}'")


def _expect_name(ts):
    token = ts.pop()
    if not _is_identifier(token):
        raise SyntaxError(f"Unexpected token '{token}', expected a parameter name")
    return token


def _parse_lambda(ts):
    ts.pop()  # consume 'lambda'
    parameters = []
    if ts.has_more() and ts.current() != ':':
        while True:
            parameters.append(_expect_name(ts))
            if ts.has_more() and ts.current() == ',':
                ts.pop()
                continue
            break
    _expect(ts, ':')
    body = _parse_expr(ts)
    return LambdaExpr(parameters, body)


def _parse_args(ts):
    operands = []
    if ts.has_more() and ts.current() == ')':
        ts.pop()
        return operands
    while True:
        operands.append(_parse_expr(ts))
        if not ts.has_more():
            raise SyntaxError("Incomplete expression")
        token = ts.pop()
        if token == ')':
            return operands
        if token == ',':
            continue
        raise SyntaxError(f"Unexpected token '{token}'")


def _parse_expr(ts):
    if not ts.has_more():
        raise SyntaxError("Incomplete expression")
    token = ts.current()
    if isinstance(token, (int, float)):
        ts.pop()
        expr = Literal(token)
    elif token == 'lambda':
        expr = _parse_lambda(ts)
    elif token == '(':
        ts.pop()
        expr = _parse_expr(ts)
        _expect(ts, ')')
    elif isinstance(token, str) and token in DELIMITERS:
        raise SyntaxError(f"Unexpected token '{token}'")
    elif isinstance(token, str) and token in KEYWORDS:
        raise SyntaxError(f"Unexpected token '{token}'")
    else:
        ts.pop()
        expr = Name(token)
    # Postfix call expressions: operator(args)(args)...
    while ts.has_more() and ts.current() == '(':
        ts.pop()
        operands = _parse_args(ts)
        expr = CallExpr(expr, operands)
    return expr


def read(s):
    """Tokenize the string `s` and parse exactly one expression from it."""
    ts = _TokenStream(tokenize(s))
    expr = _parse_expr(ts)
    if ts.has_more():
        raise SyntaxError(f"Unexpected token '{ts.current()}'")
    return expr
