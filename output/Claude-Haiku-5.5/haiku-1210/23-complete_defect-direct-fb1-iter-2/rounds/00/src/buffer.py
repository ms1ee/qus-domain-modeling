"""A simple token buffer used by the reader."""


class Buffer:
    """Holds a list of tokens and a read position within it."""

    def __init__(self, tokens):
        self.tokens = list(tokens)
        self.index = 0

    def current(self):
        """Return the token at the current position without consuming it.

        Returns None when all tokens have been consumed.
        """
        if self.index < len(self.tokens):
            return self.tokens[self.index]
        return None

    def pop(self):
        """Consume and return the current token.

        Returns None when all tokens have been consumed.
        """
        token = self.current()
        if token is not None:
            self.index += 1
        return token

    def has_more(self):
        """Return True if there are unconsumed tokens left."""
        return self.index < len(self.tokens)
