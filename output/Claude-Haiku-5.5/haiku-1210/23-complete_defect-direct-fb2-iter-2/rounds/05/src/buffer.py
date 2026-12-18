"""Token buffer used by the parser."""


class Buffer:
    """A simple cursor over a list of tokens."""

    def __init__(self, tokens):
        self.tokens = list(tokens)
        self.index = 0

    def has_more(self):
        """Return True if there are unread tokens left."""
        return self.index < len(self.tokens)

    def current(self):
        """Return the current token without consuming it, or None at the end."""
        if self.has_more():
            return self.tokens[self.index]
        return None

    def pop(self):
        """Consume and return the current token, or None at the end."""
        if not self.has_more():
            return None
        token = self.tokens[self.index]
        self.index += 1
        return token

    def __repr__(self):
        return "Buffer(%r, index=%d)" % (self.tokens, self.index)
