"""A simple cursor over a list of tokens, used by the parser."""


class Buffer:
    """Sequential access to a list of tokens."""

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
        tok = self.tokens[self.index]
        self.index += 1
        return tok

    def has_more(self):
        """Return True if unconsumed tokens remain."""
        return self.index < len(self.tokens)
