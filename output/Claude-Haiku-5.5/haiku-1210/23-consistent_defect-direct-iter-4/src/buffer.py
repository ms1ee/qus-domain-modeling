"""A simple token buffer used by the reader."""


class Buffer:
    """Sequential access to a list of tokens."""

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
        tok = self.current()
        if self._index < len(self._tokens):
            self._index += 1
        return tok

    def has_more(self):
        """Return True if there are unconsumed tokens."""
        return self._index < len(self._tokens)
