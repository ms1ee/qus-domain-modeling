"""A simple token buffer used by the reader."""


class Buffer:
    """Sequential access to a list of tokens."""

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
        """Consume and return the current token, or None if exhausted."""
        token = self.current()
        if token is not None:
            self.index += 1
        return token

    def has_more(self):
        """Return True if unconsumed tokens remain."""
        return self.index < len(self.tokens)
