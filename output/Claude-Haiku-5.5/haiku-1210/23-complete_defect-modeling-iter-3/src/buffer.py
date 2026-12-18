"""Token buffer used by the parser."""


class Buffer:
    """A simple cursor over a sequence of tokens."""

    def __init__(self, tokens):
        self._tokens = list(tokens)
        self._index = 0

    def current(self):
        """Return the token at the cursor without consuming it, or None at the end."""
        if self._index < len(self._tokens):
            return self._tokens[self._index]
        return None

    def pop(self):
        """Consume and return the token at the cursor, or None at the end."""
        if self._index < len(self._tokens):
            token = self._tokens[self._index]
            self._index += 1
            return token
        return None

    def has_more(self):
        """Return True if there are unconsumed tokens."""
        return self._index < len(self._tokens)

    def position(self):
        """Return the index of the next unconsumed token."""
        return self._index

    def __len__(self):
        return len(self._tokens) - self._index

    def __repr__(self):
        return f"Buffer({self._tokens[self._index:]!r})"
