"""A simple token buffer used by the reader."""


class Buffer:
    """A sequence of tokens that can be consumed from the front."""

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

    def pop(self):
        """Consume and return the next token."""
        if not self.has_more():
            raise IndexError("pop from an exhausted buffer")
        token = self._tokens[self._index]
        self._index += 1
        return token

    def __len__(self):
        return len(self._tokens) - self._index

    def __repr__(self):
        return f"Buffer({self._tokens[self._index:]!r})"
