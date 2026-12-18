"""A simple cursor over a list of tokens, used by the parser."""


class Buffer:
    """Holds a sequence of tokens and tracks the current position."""

    def __init__(self, tokens=()):
        self._tokens = list(tokens)
        self._index = 0

    def has_more(self):
        """Return True if there are unread tokens left."""
        return self._index < len(self._tokens)

    def current(self):
        """Return the next unread token without consuming it, or None at the end."""
        if self.has_more():
            return self._tokens[self._index]
        return None

    def advance(self):
        """Consume the current token."""
        if self.has_more():
            self._index += 1

    def __repr__(self):
        return f"Buffer({self._tokens!r}, index={self._index})"
