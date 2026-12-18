"""A simple cursor over a list of tokens used by the reader."""


class Buffer:
    """Holds a list of tokens and tracks the current read position."""

    def __init__(self, tokens):
        self.tokens = list(tokens)
        self.index = 0

    def has_more(self):
        """Return True if there are unread tokens left."""
        return self.index < len(self.tokens)

    def current(self):
        """Return the next unread token without consuming it, or None at the end."""
        if self.has_more():
            return self.tokens[self.index]
        return None

    def pop(self):
        """Consume and return the next token.

        Raises SyntaxError("Incomplete expression") if no tokens remain.
        """
        if not self.has_more():
            raise SyntaxError("Incomplete expression")
        token = self.tokens[self.index]
        self.index += 1
        return token
