"""A simple cursor over a list of tokens used by the reader."""


class Buffer:
    """Holds a list of tokens and a cursor pointing to the next one."""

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

    def pop(self):
        """Consume and return the next token, or None if none remain."""
        if not self.has_more():
            return None
        token = self.tokens[self.index]
        self.index += 1
        return token
