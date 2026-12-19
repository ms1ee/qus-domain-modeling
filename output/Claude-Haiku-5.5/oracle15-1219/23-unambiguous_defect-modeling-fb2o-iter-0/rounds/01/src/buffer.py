"""Token buffer used by the reader (parser) to walk a token list."""


class Buffer:
    """A simple cursor over a list of tokens."""

    def __init__(self, tokens):
        self.tokens = list(tokens)
        self.index = 0

    def has_more(self):
        """Return True if there are unconsumed tokens left."""
        return self.index < len(self.tokens)

    def current(self):
        """Return the next unconsumed token without consuming it, or None."""
        if self.has_more():
            return self.tokens[self.index]
        return None

    def advance(self):
        """Consume and return the next token.

        Raises SyntaxError("Incomplete expression") when no tokens remain.
        """
        token = self.current()
        if token is None:
            raise SyntaxError("Incomplete expression")
        self.index += 1
        return token
