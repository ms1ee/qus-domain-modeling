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

        Raises SyntaxError if the buffer is exhausted.
        """
        tok = self.current()
        if tok is None:
            raise SyntaxError("Incomplete expression")
        self.index += 1
        return tok
