"""Lexer and parser for PyCombinator.

Grammar (informal):
    expr    := primary ( '(' [ expr { ',' expr } ] ')' )*
    primary := NUMERAL | NAME | '(' expr ')' | lambda
    lambda  := ('lambda' | 'fn') [ NAME { ',' NAME } ] ':' expr
"""

import re

from src.buffer import Buffer
from src.expr import Literal, Name, CallExpr, LambdaExpr

DELIMITERS = ("(", ")", ",", ":")
KEYWORDS = ("lambda", "fn")

_NUMERAL_RE = re.compile(r"-?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)")
_NUMERAL_START = "0123456789-."


def _syntax_error(message, line, column, text):
    """Build a SyntaxError carrying location information."""
    error = SyntaxError(message)
    error.lineno = line
    error.offset = column
    error.text = text
    return error


def _scan(text):
    """Scan text into a list of (value, line, column) tuples."""
    tokens = []
    index = 0
    length = len(text)
    line = 1
    line_start = 0
    while index < length:
        ch = text[index]
        column = index - line_start + 1
        if ch == "\n":
            line += 1
            index += 1
            line_start = index
            continue
        if ch.isspace():
            index += 1
            continue
        if ch in DELIMITERS:
            tokens.append((ch, line, column))
            index += 1
            continue
        if ch == "_" or ch.isalpha():
            end = index + 1
            while end < length and (text[end] == "_" or text[end].isalnum()):
                end += 1
            tokens.append((text[index:end], line, column))
            index = end
            continue
        if ch in _NUMERAL_START:
            end = index + 1
            while end < length and (text[end].isalnum() or text[end] in "._-"):
                end += 1
            lexeme = text[index:end]
            if not _NUMERAL_RE.fullmatch(lexeme):
                raise _syntax_error(
                    "'%s' is not a numeral" % lexeme, line, column, text
                )
            value = float(lexeme) if "." in lexeme else int(lexeme)
            tokens.append((value, line, column))
            index = end
            continue
        raise _syntax_error("'%s' is not a token" % ch, line, column, text)
    return tokens


def tokenize(s):
    """Convert a string into a list of tokens.

    Numeral tokens are returned as Python numbers; every other token is a str.
    """
    return [value for value, _, _ in _scan(s)]


def next_token(src):
    """Consume and return the next token from the buffer."""
    if not src.has_more():
        raise SyntaxError("Incomplete expression")
    return src.pop()


def _is_numeral(tok):
    return isinstance(tok, (int, float)) and not isinstance(tok, bool)


def _is_keyword(tok):
    return isinstance(tok, str) and tok in KEYWORDS


def _is_name(tok):
    return isinstance(tok, str) and tok not in DELIMITERS and tok not in KEYWORDS


def _read_lambda(src):
    """Parse the parameter list and body after a lambda keyword."""
    params = []
    tok = next_token(src)
    if tok != ":":
        while True:
            if not _is_name(tok):
                raise SyntaxError("'%s' is not a parameter name" % (tok,))
            params.append(tok)
            tok = next_token(src)
            if tok == ":":
                break
            if tok != ",":
                raise SyntaxError(
                    "Expected ',' or ':' in parameter list but got '%s'" % (tok,)
                )
            tok = next_token(src)
    body = _read_expr(src)
    return LambdaExpr(params, body)


def _read_primary(src):
    """Parse a primary expression: literal, name, parenthesized, or lambda."""
    tok = next_token(src)
    if _is_numeral(tok):
        return Literal(tok)
    if tok == "(":
        expr = _read_expr(src)
        closing = next_token(src)
        if closing != ")":
            raise SyntaxError("Expected ')' but got '%s'" % (closing,))
        return expr
    if _is_keyword(tok):
        return _read_lambda(src)
    if _is_name(tok):
        return Name(tok)
    raise SyntaxError("Unexpected token '%s'" % (tok,))


def _read_expr(src):
    """Parse an expression including any trailing call suffixes."""
    expr = _read_primary(src)
    while src.has_more() and src.current() == "(":
        next_token(src)
        operands = []
        if src.has_more() and src.current() == ")":
            next_token(src)
        else:
            while True:
                operands.append(_read_expr(src))
                tok = next_token(src)
                if tok == ",":
                    continue
                if tok == ")":
                    break
                raise SyntaxError("Expected ',' or ')' but got '%s'" % (tok,))
        expr = CallExpr(expr, operands)
    return expr


def read(s):
    """Tokenize the string and parse exactly one expression from it."""
    src = Buffer(tokenize(s))
    if not src.has_more():
        raise SyntaxError("Incomplete expression")
    expr = _read_expr(src)
    if src.has_more():
        raise SyntaxError("Unexpected token '%s' after expression" % (src.current(),))
    return expr
