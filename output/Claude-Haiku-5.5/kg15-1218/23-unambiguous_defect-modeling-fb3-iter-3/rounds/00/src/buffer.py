"""Token buffer used by the reader (parser input)."""


class Buffer:
    """A simple cursor over a list of tokens."""

    def __init__(self, tokens=()):
        self.tokens = list(tokens)
        self.index = 0

    def current(self):
        """Return the current token without consuming it, or None at the end."""
        if self.index < len(self.tokens):
            return self.tokens[self.index]
        return None

    def pop(self):
        """Consume and return the current token, or None at the end."""
        token = self.current()
        if token is not None:
            self.index += 1
        return token

    def is_empty(self):
        """Return True when no tokens remain."""
        return self.index >= len(self.tokens)

    def __len__(self):
        return len(self.tokens) - self.index
