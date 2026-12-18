"""A simple token buffer used by the reader."""


class Buffer:
    """Sequential access to a list of tokens."""

    def __init__(self, tokens):
        self._tokens = list(tokens)
        self._index = 0

    def current(self):
        """Return the next token without consuming it, or None if exhausted."""
        if self._index < len(self._tokens):
            return self._tokens[self._index]
        return None

    def pop(self):
        """Consume and return the next token.

        Raises SyntaxError("Incomplete expression") if no tokens remain.
        """
        if self._index >= len(self._tokens):
            raise SyntaxError("Incomplete expression")
        token = self._tokens[self._index]
        self._index += 1
        return token

    def __len__(self):
        return len(self._tokens) - self._index
