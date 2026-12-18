"""Token buffer used by the reader (parser)."""


class Buffer:
    """A simple cursor over a list of tokens."""

    def __init__(self, tokens):
        self._tokens = list(tokens)
        self._index = 0

    def has_more(self):
        """Return True if there are unconsumed tokens."""
        return self._index < len(self._tokens)

    def current(self):
        """Return the next unconsumed token without consuming it, or None."""
        if self.has_more():
            return self._tokens[self._index]
        return None

    def pop(self):
        """Consume and return the next token. Caller must check has_more() first."""
        if not self.has_more():
            raise IndexError("pop from an exhausted buffer")
        token = self._tokens[self._index]
        self._index += 1
        return token
