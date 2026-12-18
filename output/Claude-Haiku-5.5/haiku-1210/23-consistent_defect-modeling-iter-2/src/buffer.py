"""A simple token buffer used by the reader (parser)."""


class Buffer:
    """Holds a list of tokens and tracks the current read position."""

    def __init__(self, tokens):
        self.tokens = list(tokens)
        self.index = 0

    def current(self):
        """Return the token at the current position without consuming it, or None."""
        if self.index < len(self.tokens):
            return self.tokens[self.index]
        return None

    def pop(self):
        """Consume and return the current token, or None if the buffer is exhausted."""
        tok = self.current()
        if tok is not None:
            self.index += 1
        return tok

    def has_more(self):
        """Return True if unconsumed tokens remain."""
        return self.index < len(self.tokens)

    def __repr__(self):
        return f"Buffer({self.tokens!r}, index={self.index})"
