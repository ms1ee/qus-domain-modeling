"""A simple cursor over a list of tokens."""


class Buffer:
    """Sequential access to a list of tokens."""

    def __init__(self, tokens):
        self.tokens = list(tokens)
        self.index = 0

    def current(self):
        """Return the token at the cursor without consuming it, or None."""
        if self.index < len(self.tokens):
            return self.tokens[self.index]
        return None

    def pop(self):
        """Consume and return the token at the cursor, or None if exhausted."""
        token = self.current()
        if token is not None:
            self.index += 1
        return token

    def exhausted(self):
        """Return True when every token has been consumed."""
        return self.index >= len(self.tokens)
