"""A simple cursor over a list of tokens used by the reader."""


class Buffer:
    """Cursor over a list of tokens.

    The buffer keeps track of the position of the next token to be read.
    """

    def __init__(self, tokens):
        self.tokens = list(tokens)
        self.index = 0

    def current(self):
        """Return the next unread token without consuming it, or None at the end."""
        if self.index < len(self.tokens):
            return self.tokens[self.index]
        return None

    def pop(self):
        """Consume and return the next token, or None if no tokens remain."""
        token = self.current()
        if token is not None:
            self.index += 1
        return token

    def has_more(self):
        """Return True if unread tokens remain in the buffer."""
        return self.index < len(self.tokens)
