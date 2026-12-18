"""Token buffer used by the reader to walk a token sequence."""


class Buffer:
    """A sequence of tokens with a cursor pointing at the next token."""

    def __init__(self, tokens):
        self.tokens = list(tokens)
        self.index = 0

    def current(self):
        """Return the token at the cursor without consuming it, or None at the end."""
        if self.index < len(self.tokens):
            return self.tokens[self.index]
        return None

    def has_more(self):
        """Return True if unconsumed tokens remain."""
        return self.index < len(self.tokens)

    def advance(self):
        """Move the cursor forward by one token."""
        if self.index < len(self.tokens):
            self.index += 1
