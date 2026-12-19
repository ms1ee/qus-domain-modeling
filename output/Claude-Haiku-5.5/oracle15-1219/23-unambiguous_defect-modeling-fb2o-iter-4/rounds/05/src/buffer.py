"""A simple token buffer with a read position."""


class Buffer:
    """A sequence of tokens consumed from left to right."""

    def __init__(self, tokens):
        self.tokens = list(tokens)
        self.index = 0

    def more_tokens(self):
        """Return True if there are unconsumed tokens left."""
        return self.index < len(self.tokens)

    def current(self):
        """Return the next unconsumed token without consuming it, or None."""
        if self.more_tokens():
            return self.tokens[self.index]
        return None

    def pop(self):
        """Consume and return the next token, or None if the buffer is empty."""
        if not self.more_tokens():
            return None
        token = self.tokens[self.index]
        self.index += 1
        return token
