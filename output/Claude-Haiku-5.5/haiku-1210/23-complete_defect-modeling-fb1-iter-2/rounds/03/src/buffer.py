"""A simple cursor over a list of tokens, used by the parser."""


class Buffer:
    """Holds a list of tokens and a cursor pointing at the next token to read."""

    def __init__(self, tokens):
        self.tokens = list(tokens)
        self.index = 0

    def has_more(self):
        """Return True if there are unread tokens left."""
        return self.index < len(self.tokens)

    def current(self):
        """Return the next unread token without consuming it, or None if exhausted."""
        if self.has_more():
            return self.tokens[self.index]
        return None

    def advance(self):
        """Consume and return the next token. Caller must ensure has_more() is True."""
        token = self.tokens[self.index]
        self.index += 1
        return token
