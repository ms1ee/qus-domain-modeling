"""A simple cursor over a list of tokens."""


class Buffer:
    """Sequential access to a list of tokens.

    current() returns the next token without consuming it, or None when the
    buffer is exhausted. pop() consumes and returns the next token, or None
    when the buffer is exhausted.
    """

    def __init__(self, tokens):
        self.tokens = list(tokens)
        self.index = 0

    def current(self):
        if self.index < len(self.tokens):
            return self.tokens[self.index]
        return None

    def pop(self):
        tok = self.current()
        if tok is not None:
            self.index += 1
        return tok

    def __repr__(self):
        return f"Buffer({self.tokens!r}, index={self.index})"
