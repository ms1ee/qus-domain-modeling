"""A simple token cursor used by the reader."""


class Buffer:
    """A cursor over a list of tokens.

    ``current()`` peeks at the next token without consuming it, ``pop()``
    consumes and returns it. Both return ``None`` once the tokens are exhausted.
    """

    def __init__(self, tokens):
        self.tokens = list(tokens)
        self.index = 0

    def current(self):
        """Return the next unconsumed token, or None if there is none."""
        if self.index < len(self.tokens):
            return self.tokens[self.index]
        return None

    def peek(self, offset=1):
        """Return the token ``offset`` positions after the current one, or None."""
        idx = self.index + offset
        if 0 <= idx < len(self.tokens):
            return self.tokens[idx]
        return None

    def pop(self):
        """Consume and return the next token, or None if there is none."""
        token = self.current()
        if token is not None:
            self.index += 1
        return token

    def has_more(self):
        """Return True if unconsumed tokens remain."""
        return self.index < len(self.tokens)
