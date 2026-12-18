"""A simple token buffer used by the reader."""


class Buffer:
    """Holds a list of tokens and tracks the current read position."""

    def __init__(self, tokens):
        self._tokens = list(tokens)
        self._index = 0

    def has_more(self):
        """Return True if there are unread tokens left."""
        return self._index < len(self._tokens)

    def current(self):
        """Return the next unread token without consuming it, or None."""
        if self.has_more():
            return self._tokens[self._index]
        return None

    def pop(self):
        """Consume and return the next token, or None if exhausted."""
        token = self.current()
        if self.has_more():
            self._index += 1
        return token
