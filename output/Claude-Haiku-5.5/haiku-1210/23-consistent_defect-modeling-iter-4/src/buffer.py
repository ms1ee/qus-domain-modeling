"""A simple cursor over a list of tokens."""


class Buffer:
    """Sequential reader over a list of tokens.

    The buffer holds a list of tokens and an index pointing at the next
    token to be consumed. ``current()`` peeks at the next token without
    consuming it, and ``pop()`` consumes it.
    """

    def __init__(self, tokens):
        self.tokens = list(tokens)
        self.index = 0

    def has_more(self):
        """Return True if there are unconsumed tokens left."""
        return self.index < len(self.tokens)

    def current(self):
        """Return the next token without consuming it, or None if exhausted."""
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
        return f"Buffer({self.tokens!r}, index={self.index})"
