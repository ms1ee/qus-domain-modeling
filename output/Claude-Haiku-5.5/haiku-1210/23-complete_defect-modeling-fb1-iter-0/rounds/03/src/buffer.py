"""Token buffer used by the parser."""


class Buffer:
    """A read-only sequence of tokens with a movable read position."""

    def __init__(self, tokens):
        self._tokens = list(tokens)
        self._index = 0

    def has_more(self):
        """Return True if there are unread tokens left."""
        return self._index < len(self._tokens)

    def current(self):
        """Return the front token without consuming it, or None if empty."""
        if self.has_more():
            return self._tokens[self._index]
        return None

    def remove_front(self):
        """Consume and return the front token, or None if empty."""
        tok = self.current()
        if tok is not None:
            self._index += 1
        return tok

    def __repr__(self):
        return f"Buffer({self._tokens[self._index:]!r})"
