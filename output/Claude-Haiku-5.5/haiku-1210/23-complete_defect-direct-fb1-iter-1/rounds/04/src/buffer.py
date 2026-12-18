"""A simple token buffer with one-token lookahead."""


class Buffer:
    """Sequence of tokens consumed from left to right.

    current() returns the next token without consuming it, or None at the end.
    pop() consumes and returns the next token, or None at the end.
    """

    def __init__(self, input_iterable):
        self.tokens = list(input_iterable)
        self.index = 0

    def current(self):
        if self.index < len(self.tokens):
            return self.tokens[self.index]
        return None

    def pop(self):
        token = self.current()
        if token is not None:
            self.index += 1
        return token

    def __len__(self):
        return len(self.tokens) - self.index

    def __repr__(self):
        return f"Buffer({self.tokens[self.index:]!r})"
