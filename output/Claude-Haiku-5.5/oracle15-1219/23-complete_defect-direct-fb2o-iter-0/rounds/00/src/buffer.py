"""A simple token buffer used by the reader (parser)."""


class Buffer:
    """Holds a list of tokens and provides peek/consume operations."""

    def __init__(self, tokens):
        self.tokens = list(tokens)
        self.index = 0

    def current(self):
        """Return the next token without consuming it, or None if exhausted."""
        if self.index < len(self.tokens):
            return self.tokens[self.index]
        return None

    def pop(self):
        """Consume and return the next token, or None if exhausted."""
        token = self.current()
        if token is not None:
            self.index += 1
        return token

    def has_more(self):
        """Return True if there are unconsumed tokens left."""
        return self.index < len(self.tokens)
