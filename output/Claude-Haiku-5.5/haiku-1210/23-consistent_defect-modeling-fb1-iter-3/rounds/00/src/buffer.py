"""A cursor over a list of tokens, used by the reader."""


class Buffer:
    """Sequential access to a list of tokens.

    The parser looks at the next token with ``current()`` and consumes it
    with ``pop()``. Reading past the end raises ``SyntaxError``.
    """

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
        """Consume and return the next token."""
        if not self.has_more():
            raise SyntaxError("Incomplete expression")
        token = self.tokens[self.index]
        self.index += 1
        return token
