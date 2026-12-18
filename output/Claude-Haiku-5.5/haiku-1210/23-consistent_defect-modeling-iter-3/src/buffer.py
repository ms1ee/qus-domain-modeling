"""Token buffer used by the reader."""


class Buffer:
    """A simple cursor over a list of tokens."""

    def __init__(self, tokens):
        self.tokens = list(tokens)
        self.index = 0

    def has_more(self):
        """Return True if there are unread tokens left."""
        return self.index < len(self.tokens)

    def current(self):
        """Return the next token without consuming it, or None if exhausted."""
        if self.has_more():
            return self.tokens[self.index]
        return None

    def pop(self):
        """Consume and return the next token, or None if exhausted."""
        if not self.has_more():
            return None
        token = self.tokens[self.index]
        self.index += 1
        return token

    def __len__(self):
        return len(self.tokens) - self.index
