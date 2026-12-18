"""A simple token buffer used by the parser."""


class Buffer:
    """A sequence of tokens with a cursor.

    current() returns the token under the cursor without consuming it,
    or None when the buffer is exhausted. pop() consumes and returns it.
    """

    def __init__(self, tokens):
        self.tokens = list(tokens)
        self.index = 0

    def current(self):
        if self.index < len(self.tokens):
            return self.tokens[self.index]
        return None

    def pop(self):
        if self.index >= len(self.tokens):
            raise IndexError("pop from an exhausted buffer")
        token = self.tokens[self.index]
        self.index += 1
        return token

    def __len__(self):
        return len(self.tokens) - self.index

    def __repr__(self):
        return f"Buffer({self.tokens[self.index:]!r})"
