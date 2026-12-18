"""Token buffer used by the reader (parser) to walk a token sequence."""


class Buffer:
    """A simple cursor over a list of tokens."""

    def __init__(self, tokens):
        self.tokens = list(tokens)
        self.index = 0

    def current(self):
        """Return the current token without consuming it, or None at the end."""
        if self.index < len(self.tokens):
            return self.tokens[self.index]
        return None

    def pop(self):
        """Advance the cursor past the current token."""
        if self.index < len(self.tokens):
            self.index += 1

    def has_more(self):
        """Return True if there are unconsumed tokens."""
        return self.index < len(self.tokens)
