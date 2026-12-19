"""Token buffer used by the reader (parser)."""


class Buffer:
    """A simple cursor over a list of tokens."""

    def __init__(self, tokens):
        self.tokens = list(tokens)
        self.index = 0

    def has_more(self):
        """Return True if there are unconsumed tokens left."""
        return self.index < len(self.tokens)

    def peek(self):
        """Return the next token without consuming it, or None at the end."""
        if self.has_more():
            return self.tokens[self.index]
        return None

    def pop(self):
        """Consume and return the next token.

        Raises IndexError if the buffer is exhausted.
        """
        if not self.has_more():
            raise IndexError("buffer exhausted")
        token = self.tokens[self.index]
        self.index += 1
        return token
