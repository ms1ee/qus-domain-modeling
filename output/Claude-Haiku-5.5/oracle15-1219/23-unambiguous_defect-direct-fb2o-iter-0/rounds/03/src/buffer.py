"""A simple cursor over a sequence of tokens."""


class Buffer:
    """A cursor over a list of tokens.

    The buffer keeps track of the position of the next token to be read.
    """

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
        tok = self.current()
        if tok is not None:
            self.index += 1
        return tok

    def __repr__(self):
        return f"Buffer({self.tokens!r}, index={self.index})"
