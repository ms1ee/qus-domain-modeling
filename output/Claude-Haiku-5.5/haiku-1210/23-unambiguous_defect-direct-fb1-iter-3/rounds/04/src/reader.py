"""Lexical analysis (tokenize) and syntax analysis (read) for PyCombinator."""

import string

from src.buffer import Buffer
from src.expr import Literal, Name, CallExpr, LambdaExpr

_DELIMITERS = ("(", ")", ",", ":")
_KEYWORD_LAMBDA = "lambda"
_DIGITS = frozenset(string.digits)
_NAME_START = frozenset(string.ascii_letters + "_")
_NAME_CHARS = frozenset(string.ascii_letters + string.digits + "_")
_NUMERAL_CHARS = frozenset(string.ascii_letters + string.digits + "._")
_SIGNS = ("+", "-")


def _to_numeral(text):
    """Convert numeral text to a Python int or float, or raise SyntaxError.

    Digit separators (underscores) are accepted only where Python accepts them,
    because int() and float() validate their placement.
    """
    try:
        return int(text)
    except ValueError:
        pass
    try:
        return float(text)
    except ValueError:
        raise SyntaxError(f"'{text}' is not a numeral") from None


def _read_numeral(src: Buffer, prefix=""):
    """Read a numeral starting at the current position of src.

    prefix holds an already-consumed sign, so error messages show it.
    """
    chars = []
    while True:
        c = src.current()
        if c is None:
            break
        if c in _NUMERAL_CHARS:
            chars.append(src.pop())
        elif c in "+-" and chars and chars[-1] in "eE":
            chars.append(src.pop())
        else:
            break
    return _to_numeral(prefix + "".join(chars))


def _read_name(src: Buffer):
    """Read an identifier or keyword starting at the current position of src."""
    chars = []
    while True:
        c = src.current()
        if c is None or c not in _NAME_CHARS:
            break
        chars.append(src.pop())
    return "".join(chars)


def next_token(src: Buffer):
    """Read the next token from src.

    Skips whitespace. Returns a Python number for numerals (optionally signed),
    a str for every other token, or None when the input is exhausted. Raises
    SyntaxError for characters that cannot start a token.
    """
    c = None
    while True:
        c = src.current()
        if c is None or not c.isspace():
            break
        src.pop()
    if c is None:
        return None
    if c in _DELIMITERS:
        src.pop()
        return c
    if c in _DIGITS or c == ".":
        return _read_numeral(src)
    if c in _SIGNS:
        src.pop()
        nxt = src.current()
        if nxt is not None and (nxt in _DIGITS or nxt == "."):
            return _read_numeral(src, prefix=c)
        raise SyntaxError(f"'{c}' is not a token")
    if c in _NAME_START:
        return _read_name(src)
    raise SyntaxError(f"'{c}' is not a token")


def tokenize(s: str) -> list:
    """Convert a string into a list of tokens.

    Numeral tokens are Python numbers. Every other token is a str.
    """
    src = Buffer(s)
    tokens = []
    while True:
        tok = next_token(src)
        if tok is None:
            break
        tokens.append(tok)
    return tokens


def _is_name(tok):
    """Return True if tok is a valid identifier token."""
    return isinstance(tok, str) and tok not in _DELIMITERS and tok != _KEYWORD_LAMBDA


class _Parser:
    """Recursive-descent parser over a list of tokens.

    Grammar:
        expr      := primary ( '(' arguments ')' )*
        primary   := NUMBER | NAME | '(' expr ')' | 'lambda' params ':' expr
        arguments := [ expr ( ',' expr )* ]
        params    := [ NAME ( ',' NAME )* ]
    """

    def __init__(self, tokens):
        self.tokens = tokens
        self.pos = 0

    def _peek(self):
        if self.pos < len(self.tokens):
            return self.tokens[self.pos]
        return None

    def _advance(self):
        if self.pos >= len(self.tokens):
            raise SyntaxError("Incomplete expression")
        tok = self.tokens[self.pos]
        self.pos += 1
        return tok

    def parse_expr(self):
        expr = self._parse_primary()
        while self._peek() == "(":
            self._advance()
            expr = CallExpr(expr, self._parse_arguments())
        return expr

    def _parse_arguments(self):
        args = []
        if self._peek() == ")":
            self._advance()
            return args
        while True:
            args.append(self.parse_expr())
            tok = self._advance()
            if tok == ")":
                return args
            if tok != ",":
                raise SyntaxError(f"'{tok}' is not ',' or ')' in argument list")

    def _parse_primary(self):
        tok = self._advance()
        if not isinstance(tok, str):
            return Literal(tok)
        if tok == "(":
            expr = self.parse_expr()
            closing = self._advance()
            if closing != ")":
                raise SyntaxError(f"'{closing}' is not ')'")
            return expr
        if tok == _KEYWORD_LAMBDA:
            return self._parse_lambda()
        if tok in _DELIMITERS:
            raise SyntaxError(f"'{tok}' is not the start of an expression")
        return Name(tok)

    def _parse_lambda(self):
        parameters = []
        if self._peek() == ":":
            self._advance()
        else:
            while True:
                tok = self._advance()
                if not _is_name(tok):
                    raise SyntaxError(f"'{tok}' is not a parameter name")
                if tok in parameters:
                    raise SyntaxError(f"'{tok}' is repeated in parameter list")
                parameters.append(tok)
                sep = self._advance()
                if sep == ":":
                    break
                if sep != ",":
                    raise SyntaxError(f"'{sep}' is not ',' or ':' in parameter list")
        body = self.parse_expr()
        return LambdaExpr(parameters, body)


def read(s: str):
    """Tokenize s and parse one expression from its beginning.

    Tokens after the first complete expression are ignored.
    Returns the Expr. Raises SyntaxError on malformed or incomplete input.
    """
    tokens = tokenize(s)
    parser = _Parser(tokens)
    return parser.parse_expr()
