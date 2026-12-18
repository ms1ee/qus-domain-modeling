"""A simple cursor over a list of tokens."""


class Buffer:
    """Holds a sequence of tokens and a cursor pointing at the next one."""

    def __init__(self, tokens):
        self.tokens = list(tokens)
        self.index = 0

    def current(self):
        """Return the token at the cursor without consuming it, or None if exhausted."""
        if self.index < len(self.tokens):
            return self.tokens[self.index]
        return None

    def pop(self):
        """Consume and return the token at the cursor."""
        if self.is_empty():
            raise IndexError("pop from an exhausted buffer")
        tok = self.tokens[self.index]
        self.index += 1
        return tok

    def is_empty(self):
        """Return True if no tokens remain."""
        return self.index >= len(self.tokens)

    def __repr__(self):
        return f"Buffer({self.tokens[self.index:]!r})"
