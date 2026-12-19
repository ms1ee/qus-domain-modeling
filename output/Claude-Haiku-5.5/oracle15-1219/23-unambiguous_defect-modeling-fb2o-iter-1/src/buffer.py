"""Token buffer used by the reader to walk through a token sequence."""


class Buffer:
    """A simple cursor over a list of tokens."""

    def __init__(self, tokens):
        self._tokens = list(tokens)
        self._index = 0

    def current(self):
        """Return the token at the cursor, or None if the buffer is exhausted."""
        if self._index < len(self._tokens):
            return self._tokens[self._index]
        return None

    def peek(self, offset=1):
        """Return the token `offset` positions after the cursor, or None."""
        index = self._index + offset
        if 0 <= index < len(self._tokens):
            return self._tokens[index]
        return None

    def pop(self):
        """Advance the cursor and return the token that was at the cursor (or None)."""
        token = self.current()
        if token is not None:
            self._index += 1
        return token

    def __len__(self):
        return len(self._tokens) - self._index
