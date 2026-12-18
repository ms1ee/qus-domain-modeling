"""Token buffer used by the parser."""


class Buffer:
    """A sequential cursor over a list of tokens."""

    def __init__(self, tokens=()):
        self._tokens = list(tokens)
        self._index = 0

    def has_more(self):
        """Return True if there are unread tokens left."""
        return self._index < len(self._tokens)

    def current(self):
        """Return the next unread token without consuming it, or None."""
        if self.has_more():
            return self._tokens[self._index]
        return None

    def pop(self):
        """Consume and return the next unread token."""
        if not self.has_more():
            raise IndexError("pop from exhausted buffer")
        token = self._tokens[self._index]
        self._index += 1
        return token

    def __len__(self):
        """Return the number of unread tokens."""
        return len(self._tokens) - self._index
