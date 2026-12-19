"""Token buffer used by the parser to walk through a token sequence."""


class Buffer:
    """A sequence of tokens with a read position.

    The parser inspects the next token with ``current()`` and consumes it
    with ``pop()``.
    """

    def __init__(self, tokens):
        self.tokens = list(tokens)
        self.index = 0

    def current(self):
        """Return the next unconsumed token, or None if the buffer is exhausted."""
        if self.index < len(self.tokens):
            return self.tokens[self.index]
        return None

    def pop(self):
        """Consume and return the next token, or None if the buffer is exhausted."""
        tok = self.current()
        if tok is not None:
            self.index += 1
        return tok

    def __repr__(self):
        return f"Buffer({self.tokens[self.index:]!r})"
