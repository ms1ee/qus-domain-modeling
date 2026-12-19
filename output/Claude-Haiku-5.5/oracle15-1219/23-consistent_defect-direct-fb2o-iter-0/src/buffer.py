"""A simple token buffer used by the reader."""


class Buffer:
    """A cursor over a sequence of tokens."""

    def __init__(self, tokens):
        self._tokens = list(tokens)
        self._index = 0

    def current(self):
        """Return the current token without consuming it, or None at the end."""
        if self._index < len(self._tokens):
            return self._tokens[self._index]
        return None

    def pop(self):
        """Consume and return the current token, or None at the end."""
        token = self.current()
        if self._index < len(self._tokens):
            self._index += 1
        return token

    def has_more(self):
        """Return True if there are unconsumed tokens left."""
        return self._index < len(self._tokens)

    def __len__(self):
        return len(self._tokens) - self._index
