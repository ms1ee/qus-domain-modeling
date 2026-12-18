"""Token buffer used by the reader (parser) to walk a token sequence."""


class Buffer:
    """A sequential cursor over a list of tokens."""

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
        """Consume and return the next token. Caller must ensure has_more()."""
        token = self.tokens[self.index]
        self.index += 1
        return token

    def __repr__(self):
        return f"Buffer(index={self.index}, tokens={self.tokens!r})"
