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

    def advance(self):
        """Move the cursor past the current token."""
        if self.has_more():
            self.index += 1

    def __len__(self):
        return len(self.tokens) - self.index
