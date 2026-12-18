"""A simple token buffer used by the reader."""


class Buffer:
    """Sequential access to a list of tokens.

    current() returns the next token without consuming it, or None when the
    buffer is exhausted. pop() consumes and returns the next token, or None
    when the buffer is exhausted.
    """

    def __init__(self, tokens=()):
        self.tokens = list(tokens)
        self.index = 0

    def current(self):
        """Return the next token without consuming it (None if empty)."""
        if self.index < len(self.tokens):
            return self.tokens[self.index]
        return None

    def pop(self):
        """Consume and return the next token (None if empty)."""
        token = self.current()
        if token is not None:
            self.index += 1
        return token

    def __repr__(self):
        return f"Buffer({self.tokens[self.index:]!r})"
