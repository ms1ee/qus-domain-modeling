"""Token buffer used by the reader (parser) to walk a token sequence."""


class Buffer:
    """A simple cursor over a list of tokens."""

    def __init__(self, tokens=()):
        self._tokens = list(tokens)
        self._index = 0

    def has_more(self):
        """Return True if there are unconsumed tokens left."""
        return self._index < len(self._tokens)

    def current(self):
        """Return the next unconsumed token without consuming it, or None if exhausted."""
        if self.has_more():
            return self._tokens[self._index]
        return None

    def advance(self):
        """Consume the current token (no-op when exhausted)."""
        if self.has_more():
            self._index += 1

    def __repr__(self):
        return f"Buffer({self._tokens[self._index:]!r})"
