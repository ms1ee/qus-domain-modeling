"""Token buffer used by the reader (parser) to walk a token sequence."""


class Buffer:
    """A cursor over a list of tokens."""

    def __init__(self, tokens):
        self.tokens = list(tokens)
        self.index = 0

    def current(self):
        """Return the current token without consuming it, or None if exhausted."""
        if self.index < len(self.tokens):
            return self.tokens[self.index]
        return None

    def pop(self):
        """Consume and return the current token.

        Raises SyntaxError("Incomplete expression") if no tokens remain.
        """
        tok = self.current()
        if tok is None:
            raise SyntaxError("Incomplete expression")
        self.index += 1
        return tok

    def has_more(self):
        """Return True if unconsumed tokens remain."""
        return self.index < len(self.tokens)
