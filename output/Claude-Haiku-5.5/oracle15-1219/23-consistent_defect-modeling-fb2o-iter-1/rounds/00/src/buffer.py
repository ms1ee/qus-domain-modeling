"""Token buffer used by the parser."""


class Buffer:
    """A simple cursor over a list of tokens.

    The parser consumes tokens from the buffer with ``pop`` and inspects the
    next token without consuming it with ``current``.
    """

    def __init__(self, tokens=()):
        self._tokens = list(tokens)
        self._index = 0

    def has_more(self):
        """Return True if there are unconsumed tokens left."""
        return self._index < len(self._tokens)

    def current(self):
        """Return the next unconsumed token without consuming it, or None."""
        if self.has_more():
            return self._tokens[self._index]
        return None

    def pop(self):
        """Consume and return the next token.

        Raises IndexError if the buffer is exhausted.
        """
        if not self.has_more():
            raise IndexError("pop from an exhausted buffer")
        token = self._tokens[self._index]
        self._index += 1
        return token

    def __len__(self):
        return len(self._tokens) - self._index
