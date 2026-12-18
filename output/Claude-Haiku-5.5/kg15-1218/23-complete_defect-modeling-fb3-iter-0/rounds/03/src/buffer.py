"""A cursor over a sequence of tokens, used by the reader."""


class Buffer:
    """Holds a list of tokens and tracks the position of the next token."""

    def __init__(self, tokens):
        self._tokens = list(tokens)
        self._index = 0

    def more(self):
        """Return True if there are unread tokens left."""
        return self._index < len(self._tokens)

    def current(self):
        """Return the next unread token without consuming it, or None."""
        if not self.more():
            return None
        return self._tokens[self._index]

    def pop(self):
        """Consume and return the next token.

        Raises SyntaxError("Incomplete expression") when no tokens remain.
        """
        if not self.more():
            raise SyntaxError("Incomplete expression")
        token = self._tokens[self._index]
        self._index += 1
        return token

    def __len__(self):
        return len(self._tokens) - self._index

    def __repr__(self):
        return f"Buffer({self._tokens[self._index:]!r})"
