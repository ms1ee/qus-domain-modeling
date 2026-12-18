"""A simple cursor over a list of tokens."""


class Buffer:
    """Read position over a list of tokens.

    current() peeks at the next token without consuming it.
    pop() consumes and returns the next token, or None when exhausted.
    """

    def __init__(self, tokens):
        self.tokens = list(tokens)
        self.index = 0

    def current(self):
        """Return the next token without consuming it, or None if exhausted."""
        if self.index < len(self.tokens):
            return self.tokens[self.index]
        return None

    def pop(self):
        """Consume and return the next token, or None if exhausted."""
        tok = self.current()
        if tok is not None:
            self.index += 1
        return tok

    def __repr__(self):
        return f"Buffer({self.tokens[self.index:]!r})"
