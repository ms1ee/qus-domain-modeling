"""Token buffer used by the reader to walk through a token sequence."""


class Buffer:
    """A cursor over a sequence of tokens.

    Tokens are never None, so a None return from current() or pop()
    means the buffer has been exhausted.
    """

    def __init__(self, tokens):
        self._tokens = list(tokens)
        self._index = 0

    def current(self):
        """Return the token at the cursor without advancing, or None at the end."""
        if self._index < len(self._tokens):
            return self._tokens[self._index]
        return None

    def pop(self):
        """Return the token at the cursor and advance, or None at the end."""
        token = self.current()
        if token is not None:
            self._index += 1
        return token

    def has_more(self):
        """Return True if there are unconsumed tokens."""
        return self._index < len(self._tokens)
