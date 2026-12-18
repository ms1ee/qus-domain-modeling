"""A simple token buffer used by the parser."""


class Buffer:
    """Holds a list of tokens and a cursor into it."""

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

    def pop(self):
        """Consume and return the next token, or None if exhausted."""
        tok = self.current()
        if tok is not None:
            self.index += 1
        return tok
