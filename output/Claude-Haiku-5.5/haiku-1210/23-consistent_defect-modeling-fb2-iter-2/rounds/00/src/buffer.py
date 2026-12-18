"""Token buffer used by the reader to walk through a token list."""


class Buffer:
    """A simple forward-only cursor over a list of tokens."""

    def __init__(self, tokens):
        self._tokens = list(tokens)
        self._index = 0

    def has_more(self) -> bool:
        """Return True if there are unread tokens left."""
        return self._index < len(self._tokens)

    def current(self):
        """Return the next unread token without consuming it, or None if exhausted."""
        if self.has_more():
            return self._tokens[self._index]
        return None

    def pop(self):
        """Consume and return the next token.

        Raises SyntaxError("Incomplete expression") if no tokens remain.
        """
        if not self.has_more():
            raise SyntaxError("Incomplete expression")
        token = self._tokens[self._index]
        self._index += 1
        return token
