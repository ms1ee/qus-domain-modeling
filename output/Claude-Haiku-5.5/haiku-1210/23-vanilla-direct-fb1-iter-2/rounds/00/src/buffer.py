"""A simple token buffer used by the reader."""


class Buffer:
    """A cursor over a list of tokens."""

    def __init__(self, tokens):
        self.tokens = list(tokens)
        self.index = 0

    def current(self):
        """Return the next token without consuming it, or None at the end."""
        if self.index < len(self.tokens):
            return self.tokens[self.index]
        return None

    def pop(self):
        """Consume and return the next token, or None at the end."""
        token = self.current()
        if self.index < len(self.tokens):
            self.index += 1
        return token

    def has_more(self):
        """Return True if unconsumed tokens remain."""
        return self.index < len(self.tokens)

    def __repr__(self):
        return f"Buffer({self.tokens!r}, index={self.index})"
