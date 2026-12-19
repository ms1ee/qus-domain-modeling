"""Token buffer used by the reader."""


class Buffer:
    """A simple cursor over a list of tokens."""

    def __init__(self, tokens):
        self._tokens = list(tokens)
        self._index = 0

    def current(self):
        """Return the token at the cursor without advancing, or None if exhausted."""
        if self._index < len(self._tokens):
            return self._tokens[self._index]
        return None

    def pop(self):
        """Return the token at the cursor and advance; returns None if exhausted."""
        tok = self.current()
        if self._index < len(self._tokens):
            self._index += 1
        return tok

    def __len__(self):
        return len(self._tokens) - self._index

    def __repr__(self):
        return f"Buffer({self._tokens[self._index:]!r})"
