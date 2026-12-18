"""Token buffer used by the reader to consume a token sequence in order."""


class Buffer:
    """A simple cursor over a list of tokens."""

    def __init__(self, tokens):
        self.tokens = list(tokens)
        self.index = 0

    def current(self):
        """Return the next token without consuming it, or None if exhausted."""
        if self.index < len(self.tokens):
            return self.tokens[self.index]
        return None

    def pop(self):
        """Consume and return the next token, or None if exhausted."""
        tok = self.current()
        if tok is not None:
            self.index += 1
        return tok

    def has_more(self):
        """Return True if there are unconsumed tokens."""
        return self.index < len(self.tokens)

    def remaining(self):
        """Return the number of unconsumed tokens."""
        return len(self.tokens) - self.index

    def __len__(self):
        return self.remaining()

    def __repr__(self):
        return f"Buffer({self.tokens!r}, index={self.index})"
