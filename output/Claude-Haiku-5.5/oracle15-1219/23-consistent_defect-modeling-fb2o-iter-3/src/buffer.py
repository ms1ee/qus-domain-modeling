"""A simple token buffer used by the reader."""


class Buffer:
    """Sequential access to a list of tokens."""

    def __init__(self, tokens):
        self.tokens = list(tokens)
        self.index = 0

    def current(self):
        """Return the next token without consuming it, or None if exhausted."""
        if self.index < len(self.tokens):
            return self.tokens[self.index]
        return None

    def pop(self):
        """Consume and return the next token, or None if exhausted."""
        token = self.current()
        if token is not None:
            self.index += 1
        return token

    def remaining(self):
        """Return the number of tokens not yet consumed."""
        return len(self.tokens) - self.index

    def __len__(self):
        return self.remaining()
