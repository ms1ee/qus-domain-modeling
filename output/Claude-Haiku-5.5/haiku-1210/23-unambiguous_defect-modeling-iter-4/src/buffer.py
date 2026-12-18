"""Token buffer used by the reader (parser) to walk a token sequence."""


class Buffer:
    """A simple cursor over a list of tokens."""

    def __init__(self, tokens):
        self.tokens = list(tokens)
        self.index = 0

    def has_more(self):
        """Return True if there are unconsumed tokens."""
        return self.index < len(self.tokens)

    def current(self):
        """Return the current (not yet consumed) token, or None at the end."""
        if self.has_more():
            return self.tokens[self.index]
        return None

    def pop(self):
        """Consume and return the current token.

        The caller must ensure that has_more() is True.
        """
        token = self.tokens[self.index]
        self.index += 1
        return token

    def __len__(self):
        return len(self.tokens) - self.index

    def __repr__(self):
        return f"Buffer({self.tokens!r}, index={self.index})"
