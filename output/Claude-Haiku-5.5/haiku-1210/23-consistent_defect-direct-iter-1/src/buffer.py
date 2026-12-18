"""Token buffer used by the parser."""


class Buffer:
    """A simple cursor over a list of tokens."""

    def __init__(self, tokens):
        self.tokens = list(tokens)
        self.index = 0

    def current(self):
        """Return the current token without consuming it, or None at the end."""
        if self.index < len(self.tokens):
            return self.tokens[self.index]
        return None

    def pop(self):
        """Consume and return the current token.

        Raises SyntaxError("Incomplete expression") if no tokens remain.
        """
        if self.index >= len(self.tokens):
            raise SyntaxError("Incomplete expression")
        token = self.tokens[self.index]
        self.index += 1
        return token

    def has_more(self):
        """Return True if there are unconsumed tokens."""
        return self.index < len(self.tokens)

    def __len__(self):
        return len(self.tokens) - self.index

    def __repr__(self):
        return f"Buffer({self.tokens[self.index:]!r})"
