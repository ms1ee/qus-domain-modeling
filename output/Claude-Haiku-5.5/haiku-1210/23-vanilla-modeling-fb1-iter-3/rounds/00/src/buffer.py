"""Token buffer used by the reader (parser)."""


class Buffer:
    """A simple cursor over a list of tokens."""

    def __init__(self, tokens):
        self._tokens = list(tokens)
        self._index = 0

    def has_more(self):
        """Return True if there are unread tokens left."""
        return self._index < len(self._tokens)

    def current(self):
        """Return the next unread token without consuming it, or None if empty."""
        if not self.has_more():
            return None
        return self._tokens[self._index]

    def pop(self):
        """Consume and return the next token. Caller must check has_more() first."""
        token = self._tokens[self._index]
        self._index += 1
        return token

    def remaining(self):
        """Return the number of unread tokens."""
        return len(self._tokens) - self._index

    def __len__(self):
        return self.remaining()

    def __repr__(self):
        return f"Buffer({self._tokens[self._index:]!r})"
