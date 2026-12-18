"""A simple token buffer used by the reader."""


class Buffer:
    """A sequence of tokens with a cursor.

    current() returns the token under the cursor without consuming it,
    pop() consumes and returns it. Both return/handle the end of the
    buffer gracefully (current() returns None, pop() raises IndexError).
    """

    def __init__(self, tokens=()):
        self._tokens = list(tokens)
        self._index = 0

    def has_more(self):
        """Return True if there are unconsumed tokens left."""
        return self._index < len(self._tokens)

    def current(self):
        """Return the next token without consuming it, or None at the end."""
        if self.has_more():
            return self._tokens[self._index]
        return None

    def pop(self):
        """Consume and return the next token."""
        if not self.has_more():
            raise IndexError("pop from an exhausted Buffer")
        token = self._tokens[self._index]
        self._index += 1
        return token

    def __repr__(self):
        return f"Buffer({self._tokens[self._index:]!r})"
