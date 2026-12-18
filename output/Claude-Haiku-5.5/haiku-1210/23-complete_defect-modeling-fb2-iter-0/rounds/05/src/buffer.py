"""Token buffer used by the reader to walk through a token sequence."""


class Buffer:
    """A sequential buffer over a list of tokens.

    The reader consumes tokens from the buffer one at a time. ``current``
    peeks at the next token without consuming it, while ``pop`` consumes it.
    """

    def __init__(self, tokens=()):
        self._tokens = list(tokens)
        self._index = 0

    def current(self):
        """Return the next unconsumed token, or None if the buffer is exhausted."""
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
