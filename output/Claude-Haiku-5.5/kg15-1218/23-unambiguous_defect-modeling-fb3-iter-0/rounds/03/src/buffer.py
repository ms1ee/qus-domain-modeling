"""A simple token buffer used by the reader."""


class Buffer:
    """Holds a list of tokens and a cursor that moves forward through them."""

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

        Raises SyntaxError("Incomplete expression") when no tokens remain.
        """
        if not self.has_more():
            raise SyntaxError("Incomplete expression")
        token = self.tokens[self.index]
        self.index += 1
        return token

    def __len__(self):
        return len(self.tokens) - self.index

    def __repr__(self):
        return f"Buffer({self.tokens[self.index:]!r})"
