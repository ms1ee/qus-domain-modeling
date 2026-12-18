"""A simple cursor over a list of tokens used by the parser."""


class Buffer:
    """Wraps a sequence of tokens and tracks the current read position."""

    def __init__(self, tokens):
        self.tokens = list(tokens)
        self.index = 0

    def has_more(self):
        """Return True if there is at least one unread token."""
        return self.index < len(self.tokens)

    def current(self):
        """Return the next unread token without consuming it, or None."""
        if self.has_more():
            return self.tokens[self.index]
        return None

    def pop(self):
        """Consume and return the next token, or None if exhausted."""
        if not self.has_more():
            return None
        tok = self.tokens[self.index]
        self.index += 1
        return tok
