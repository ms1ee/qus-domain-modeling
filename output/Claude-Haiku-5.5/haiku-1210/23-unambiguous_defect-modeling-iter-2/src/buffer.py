"""A cursor over a list of tokens used by the reader."""


class Buffer:
    """Sequential access to a list of tokens.

    The buffer is consumed from the front. ``peek`` returns ``None`` when
    the buffer is exhausted; tokens themselves are never ``None``.
    """

    def __init__(self, tokens):
        self.tokens = list(tokens)
        self.index = 0

    def has_more(self):
        """Return True if at least one token remains."""
        return self.index < len(self.tokens)

    def peek(self):
        """Return the next token without consuming it, or None if empty."""
        if self.has_more():
            return self.tokens[self.index]
        return None

    def pop(self):
        """Consume and return the next token.

        Raises SyntaxError("Incomplete expression") if no token remains.
        """
        if not self.has_more():
            raise SyntaxError("Incomplete expression")
        token = self.tokens[self.index]
        self.index += 1
        return token

    def __repr__(self):
        return f"Buffer({self.tokens[self.index:]!r})"
