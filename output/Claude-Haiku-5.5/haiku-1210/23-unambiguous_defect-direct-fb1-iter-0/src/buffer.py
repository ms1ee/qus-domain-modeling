"""A simple token buffer used by the parser."""


class Buffer:
    """A cursor over a list of tokens.

    ``current()`` returns the token at the cursor without consuming it, or
    ``None`` when the buffer is exhausted. ``pop()`` consumes and returns the
    current token.
    """

    def __init__(self, tokens):
        self.tokens = list(tokens)
        self.index = 0

    def current(self):
        """Return the current token, or None if no tokens remain."""
        if self.index < len(self.tokens):
            return self.tokens[self.index]
        return None

    def pop(self):
        """Consume and return the current token.

        Raises IndexError if the buffer is exhausted.
        """
        if self.index >= len(self.tokens):
            raise IndexError("pop from exhausted buffer")
        token = self.tokens[self.index]
        self.index += 1
        return token

    def has_more(self):
        """Return True if unconsumed tokens remain."""
        return self.index < len(self.tokens)

    def __len__(self):
        return len(self.tokens) - self.index
