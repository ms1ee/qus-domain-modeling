"""Token buffer used by the reader to walk a list of tokens."""


class Buffer:
    """A cursor over a list of tokens.

    The buffer never raises on exhaustion: ``current`` and ``pop`` return
    ``None`` once every token has been consumed. ``None`` is never a valid
    token, so it can safely signal the end of input.
    """

    def __init__(self, tokens=()):
        self._tokens = list(tokens)
        self._index = 0

    def current(self):
        """Return the next token without consuming it, or None if exhausted."""
        if self._index < len(self._tokens):
            return self._tokens[self._index]
        return None

    def pop(self):
        """Consume and return the next token, or None if exhausted."""
        token = self.current()
        if token is not None:
            self._index += 1
        return token

    def has_more(self):
        """Return True if unconsumed tokens remain."""
        return self._index < len(self._tokens)
