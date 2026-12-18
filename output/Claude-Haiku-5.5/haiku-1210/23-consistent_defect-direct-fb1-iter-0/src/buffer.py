"""A simple cursor over a sequence of tokens."""


class Buffer:
    """Cursor over a list of tokens used by the parser."""

    def __init__(self, tokens):
        self.tokens = list(tokens)
        self.index = 0

    def current(self):
        """Return the token at the cursor without consuming it, or None at the end."""
        if self.index < len(self.tokens):
            return self.tokens[self.index]
        return None

    def pop(self):
        """Consume and return the token at the cursor, or None at the end."""
        token = self.current()
        if token is not None:
            self.index += 1
        return token

    def __len__(self):
        """Number of tokens that have not been consumed yet."""
        return len(self.tokens) - self.index
