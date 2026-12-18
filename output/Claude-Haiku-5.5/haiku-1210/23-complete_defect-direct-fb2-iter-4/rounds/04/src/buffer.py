"""Token buffer used by the reader."""


class Buffer:
    """A simple cursor over a list of tokens."""

    def __init__(self, tokens):
        self.tokens = list(tokens)
        self.index = 0

    def current(self):
        """Return the token at the cursor, or None if the buffer is exhausted."""
        if self.index < len(self.tokens):
            return self.tokens[self.index]
        return None

    def advance(self):
        """Move the cursor forward by one token."""
        self.index += 1

    def pop(self):
        """Return the token at the cursor and move past it (None if exhausted)."""
        tok = self.current()
        if tok is not None:
            self.index += 1
        return tok

    def __repr__(self):
        return f"Buffer({self.tokens!r}, index={self.index})"
