"""Token buffer used by the reader to walk a token sequence."""


class Buffer:
    """A simple cursor over a list of tokens."""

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
        tok = self.current()
        if tok is not None:
            self.index += 1
        return tok

    def has_more(self):
        """Return True if unconsumed tokens remain."""
        return self.index < len(self.tokens)
