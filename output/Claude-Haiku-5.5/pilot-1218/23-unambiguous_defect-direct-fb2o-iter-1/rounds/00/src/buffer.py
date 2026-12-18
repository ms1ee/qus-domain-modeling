"""A simple cursor over a list of tokens."""


class Buffer:
    """Holds a sequence of tokens and tracks the current position."""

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
        token = self.current()
        if self.index < len(self.tokens):
            self.index += 1
        return token

    def has_more(self):
        """Return True if unconsumed tokens remain."""
        return self.index < len(self.tokens)
