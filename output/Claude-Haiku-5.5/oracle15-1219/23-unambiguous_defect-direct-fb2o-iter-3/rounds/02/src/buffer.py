"""A simple cursor over a list of tokens."""


class Buffer:
    """Sequential reader over a list of tokens."""

    def __init__(self, tokens):
        self.tokens = list(tokens)
        self.index = 0

    def current(self):
        """Return the token at the cursor without consuming it, or None at the end."""
        if self.index < len(self.tokens):
            return self.tokens[self.index]
        return None

    def pop(self):
        """Consume and return the token at the cursor, or None at the end."""
        if self.index < len(self.tokens):
            token = self.tokens[self.index]
            self.index += 1
            return token
        return None

    def has_more(self):
        """Return True if there are unconsumed tokens."""
        return self.index < len(self.tokens)

    def __len__(self):
        return len(self.tokens) - self.index
