"""Token buffer used by the reader (syntax analyzer)."""


class Buffer:
    """A sequence of tokens with a read position."""

    def __init__(self, tokens):
        self.tokens = list(tokens)
        self.index = 0

    def current(self):
        """Return the token at the current position without consuming it,
        or None if all tokens have been consumed."""
        if self.index < len(self.tokens):
            return self.tokens[self.index]
        return None

    def pop(self):
        """Consume and return the current token, or None if none remain."""
        token = self.current()
        if token is not None:
            self.index += 1
        return token

    def __repr__(self):
        return f"Buffer({self.tokens[self.index:]!r})"
