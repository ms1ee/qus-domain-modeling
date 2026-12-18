"""Token buffer used by the reader to consume tokens one at a time."""


class Buffer:
    """A simple cursor over a list of tokens."""

    def __init__(self, tokens):
        self.tokens = list(tokens)
        self.index = 0

    def has_more(self):
        """Return True if there are unconsumed tokens left."""
        return self.index < len(self.tokens)

    def current(self):
        """Return the next unconsumed token without consuming it, or None."""
        if self.has_more():
            return self.tokens[self.index]
        return None

    def pop(self):
        """Consume and return the next token, or None if none remain."""
        if not self.has_more():
            return None
        token = self.tokens[self.index]
        self.index += 1
        return token

    def __len__(self):
        return len(self.tokens) - self.index

    def __repr__(self):
        return f"Buffer(tokens={self.tokens!r}, index={self.index})"
