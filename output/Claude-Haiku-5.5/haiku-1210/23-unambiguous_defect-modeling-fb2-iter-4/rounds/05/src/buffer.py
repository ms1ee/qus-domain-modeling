"""Token buffer used by the reader."""


class Buffer:
    """A simple cursor over a list of tokens."""

    def __init__(self, tokens=()):
        self._tokens = list(tokens)
        self._index = 0

    def has_more(self):
        """Return True if there are unread tokens."""
        return self._index < len(self._tokens)

    def current(self):
        """Return the next unread token without consuming it, or None."""
        if self.has_more():
            return self._tokens[self._index]
        return None

    def pop(self):
        """Consume and return the next token, or None if the buffer is empty."""
        token = self.current()
        if self.has_more():
            self._index += 1
        return token

    def __repr__(self):
        return f"Buffer({self._tokens[self._index:]!r})"
