"""A simple token buffer used by the reader."""


class Buffer:
    """Sequential access to a list of tokens.

    current() returns the next token without consuming it (None at the end).
    pop() consumes and returns the next token (None at the end).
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

    def __len__(self):
        return len(self.tokens) - self.index
