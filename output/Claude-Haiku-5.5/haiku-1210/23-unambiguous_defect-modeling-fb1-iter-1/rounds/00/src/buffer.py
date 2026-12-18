"""Token buffer used by the parser to walk through a token sequence."""


class Buffer:
    """A sequential cursor over a list of tokens."""

    def __init__(self, tokens):
        self.tokens = list(tokens)
        self.index = 0

    def current(self):
        """Return the token at the cursor without advancing, or None at the end."""
        if self.index < len(self.tokens):
            return self.tokens[self.index]
        return None

    def pop(self):
        """Return the token at the cursor and advance past it, or None at the end."""
        if self.index < len(self.tokens):
            token = self.tokens[self.index]
            self.index += 1
            return token
        return None

    def has_more(self):
        """Return True if unconsumed tokens remain."""
        return self.index < len(self.tokens)

    def __repr__(self):
        return f"Buffer({self.tokens!r}, index={self.index})"
