"""A simple token buffer used by the reader."""


class Buffer:
    """Sequential access to a list of tokens."""

    def __init__(self, tokens):
        self.tokens = list(tokens)
        self.index = 0

    def has_more(self):
        """Return True if there are unread tokens left."""
        return self.index < len(self.tokens)

    def current(self):
        """Return the next unread token without consuming it, or None."""
        if self.has_more():
            return self.tokens[self.index]
        return None

    def pop(self):
        """Consume and return the next token, or None if exhausted."""
        token = self.current()
        if self.has_more():
            self.index += 1
        return token

    def __repr__(self):
        return f"Buffer({self.tokens[self.index:]!r})"
