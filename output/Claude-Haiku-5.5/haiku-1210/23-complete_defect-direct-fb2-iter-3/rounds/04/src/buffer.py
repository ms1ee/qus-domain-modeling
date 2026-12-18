"""A simple cursor over a sequence of tokens."""


class Buffer:
    """Cursor over a list of tokens used by the parser."""

    def __init__(self, input_iterable):
        self._tokens = list(input_iterable)
        self._index = 0

    def has_more(self):
        """Return True if there are unconsumed tokens."""
        return self._index < len(self._tokens)

    def current(self):
        """Return the next unconsumed token without consuming it, or None."""
        if self.has_more():
            return self._tokens[self._index]
        return None

    def pop(self):
        """Consume and return the next token, or None if exhausted."""
        tok = self.current()
        if tok is not None or self.has_more():
            self._index += 1
        return tok
