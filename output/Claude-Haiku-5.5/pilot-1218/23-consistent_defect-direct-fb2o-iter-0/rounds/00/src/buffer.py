"""A simple token buffer with a movable read position."""


class Buffer:
    """Sequence of tokens consumed from left to right."""

    def __init__(self, tokens):
        self.tokens = list(tokens)
        self.index = 0

    def has_more(self):
        """Return True if there are unconsumed tokens left."""
        return self.index < len(self.tokens)

    def current(self):
        """Return the next token without consuming it, or None at the end."""
        if self.has_more():
            return self.tokens[self.index]
        return None

    def pop(self):
        """Consume and return the next token, or None at the end."""
        if not self.has_more():
            return None
        token = self.tokens[self.index]
        self.index += 1
        return token
