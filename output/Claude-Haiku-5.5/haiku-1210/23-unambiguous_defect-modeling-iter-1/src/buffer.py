"""Token buffer consumed by the reader."""


class Buffer:
    """A simple cursor over a list of tokens."""

    def __init__(self, tokens=()):
        self._tokens = list(tokens)
        self._index = 0

    def current(self):
        """Return the next token without consuming it, or None when exhausted."""
        if self._index < len(self._tokens):
            return self._tokens[self._index]
        return None

    def pop(self):
        """Consume and return the next token, or None when exhausted."""
        if self.is_empty():
            return None
        tok = self._tokens[self._index]
        self._index += 1
        return tok

    def is_empty(self):
        """Return True when no tokens remain."""
        return self._index >= len(self._tokens)

    def __len__(self):
        return len(self._tokens) - self._index

    def __repr__(self):
        return f"Buffer({self._tokens[self._index:]!r})"
