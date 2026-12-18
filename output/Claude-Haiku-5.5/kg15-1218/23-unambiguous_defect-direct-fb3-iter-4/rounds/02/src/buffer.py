"""A simple token buffer used by the reader (parser)."""


class Buffer:
    """A cursor over a list of tokens.

    The buffer never yields None for a real token, so None is used to
    signal that the buffer has been exhausted.
    """

    def __init__(self, tokens):
        self.tokens = list(tokens)
        self.index = 0

    def current(self):
        """Return the current token without consuming it, or None at the end."""
        if self.index < len(self.tokens):
            return self.tokens[self.index]
        return None

    def pop(self):
        """Consume and return the current token, or None at the end."""
        token = self.current()
        if token is not None:
            self.index += 1
        return token

    def has_more(self):
        """Return True if there are unconsumed tokens left."""
        return self.index < len(self.tokens)
