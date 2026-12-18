"""Token buffer used by the reader (parser)."""


class Buffer:
    """A simple cursor over a list of tokens."""

    def __init__(self, tokens):
        self._tokens = list(tokens)
        self._index = 0

    def current(self):
        """Return the next token without consuming it, or None at the end."""
        if self._index < len(self._tokens):
            return self._tokens[self._index]
        return None

    def pop(self):
        """Consume and return the next token, or None at the end."""
        tok = self.current()
        if tok is not None:
            self._index += 1
        return tok

    def has_more(self):
        """Return True if there are unconsumed tokens left."""
        return self._index < len(self._tokens)

    def __repr__(self):
        return f"Buffer({self._tokens[self._index:]!r})"
