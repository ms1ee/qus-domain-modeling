"""Token buffer used by the reader."""


class Buffer:
    """A cursor over a sequence of tokens."""

    def __init__(self, tokens):
        self._tokens = list(tokens)
        self._index = 0

    def has_more(self):
        """Return True if there are unconsumed tokens left."""
        return self._index < len(self._tokens)

    def current(self):
        """Return the next token without consuming it, or None at the end."""
        if self.has_more():
            return self._tokens[self._index]
        return None

    def pop(self):
        """Consume and return the next token, or None at the end."""
        tok = self.current()
        if tok is not None:
            self._index += 1
        return tok
