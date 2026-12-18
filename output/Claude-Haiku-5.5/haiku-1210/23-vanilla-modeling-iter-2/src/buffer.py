"""Token buffer used by the parser to walk a token sequence."""


class Buffer:
    """A simple cursor over a list of tokens."""

    def __init__(self, tokens):
        self.tokens = list(tokens)
        self.index = 0

    def has_more(self):
        """Return True if there are unconsumed tokens."""
        return self.index < len(self.tokens)

    def current(self):
        """Return the next unconsumed token without consuming it, or None."""
        if self.has_more():
            return self.tokens[self.index]
        return None

    def pop(self):
        """Consume and return the next token, or None if the buffer is empty."""
        if not self.has_more():
            return None
        tok = self.tokens[self.index]
        self.index += 1
        return tok

    def __repr__(self):
        return f"Buffer({self.tokens[self.index:]!r})"
