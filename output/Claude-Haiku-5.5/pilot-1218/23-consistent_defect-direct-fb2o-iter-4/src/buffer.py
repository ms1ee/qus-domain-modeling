"""A simple token buffer with a cursor, used by the parser."""


class Buffer:
    """Holds a sequence of tokens and a cursor pointing at the next token."""

    def __init__(self, tokens):
        self.tokens = list(tokens)
        self.index = 0

    def has_more(self):
        """Return True if there are unread tokens left."""
        return self.index < len(self.tokens)

    def current(self):
        """Return the next token without consuming it, or None if exhausted."""
        if self.has_more():
            return self.tokens[self.index]
        return None

    def pop(self):
        """Consume and return the next token, or None if exhausted."""
        if not self.has_more():
            return None
        token = self.tokens[self.index]
        self.index += 1
        return token
