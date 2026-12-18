"""A simple token buffer used by the reader."""


class Buffer:
    """Holds a list of tokens and a cursor pointing at the next token."""

    def __init__(self, tokens):
        self._tokens = list(tokens)
        self._index = 0

    def current(self):
        """Return the token at the cursor without consuming it, or None at the end."""
        if self._index < len(self._tokens):
            return self._tokens[self._index]
        return None

    def pop(self):
        """Consume and return the token at the cursor, or None at the end."""
        token = self.current()
        if token is not None:
            self._index += 1
        return token

    def remaining(self):
        """Return the number of tokens that have not been consumed yet."""
        return len(self._tokens) - self._index

    def __len__(self):
        return self.remaining()

    def __repr__(self):
        return f"Buffer({self._tokens!r}, index={self._index})"
