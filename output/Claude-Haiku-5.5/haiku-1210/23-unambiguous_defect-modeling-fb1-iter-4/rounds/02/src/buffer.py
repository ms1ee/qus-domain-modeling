"""Token buffer used by the reader (parser)."""


class Buffer:
    """A simple cursor over a sequence of tokens."""

    def __init__(self, tokens):
        self._tokens = list(tokens)
        self._index = 0

    def is_empty(self):
        """Return True when all tokens have been consumed."""
        return self._index >= len(self._tokens)

    def current(self):
        """Return the next token without consuming it, or None if empty."""
        if self.is_empty():
            return None
        return self._tokens[self._index]

    def pop(self):
        """Consume and return the next token.

        Raises SyntaxError("Incomplete expression") if no tokens remain.
        """
        if self.is_empty():
            raise SyntaxError("Incomplete expression")
        token = self._tokens[self._index]
        self._index += 1
        return token

    def position(self):
        """Return the index of the next token to be consumed."""
        return self._index

    def __len__(self):
        return len(self._tokens) - self._index
