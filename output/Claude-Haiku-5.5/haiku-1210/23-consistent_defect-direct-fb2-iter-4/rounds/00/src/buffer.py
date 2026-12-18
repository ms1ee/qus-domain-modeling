"""A simple token buffer used by the reader (parser)."""


class Buffer:
    """A cursor over a list of tokens."""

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
        if token is not None:
            self._index += 1
        return token

    def __repr__(self):
        return f"Buffer({self._tokens[self._index:]!r})"
