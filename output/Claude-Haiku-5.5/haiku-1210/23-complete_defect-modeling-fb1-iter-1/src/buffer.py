"""A simple cursor over a list of tokens."""


class Buffer:
    """Sequential reader over a list of tokens."""

    def __init__(self, tokens):
        self.tokens = list(tokens)
        self.index = 0

    def has_more(self):
        """Return True if unread tokens remain."""
        return self.index < len(self.tokens)

    def current(self):
        """Return the next unread token without consuming it, or None."""
        if self.index < len(self.tokens):
            return self.tokens[self.index]
        return None

    def pop(self):
        """Consume and return the next token, or None if exhausted."""
        if self.index < len(self.tokens):
            token = self.tokens[self.index]
            self.index += 1
            return token
        return None
