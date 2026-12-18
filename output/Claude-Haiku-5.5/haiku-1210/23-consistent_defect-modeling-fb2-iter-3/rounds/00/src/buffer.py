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
        """Consume and return the next token.

        Raises SyntaxError("Incomplete expression") if no tokens remain.
        """
        if self._index >= len(self._tokens):
            raise SyntaxError("Incomplete expression")
        token = self._tokens[self._index]
        self._index += 1
        return token

    def has_more(self):
        """Return True if unconsumed tokens remain."""
        return self._index < len(self._tokens)
