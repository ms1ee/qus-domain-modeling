"""A simple token buffer used by the parser."""


class Buffer:
    """A sequence of tokens with a read cursor.

    current() returns the next token without consuming it (or None when the
    buffer is exhausted). pop() consumes and returns the next token, raising
    SyntaxError("Incomplete expression") when no tokens remain.
    """

    def __init__(self, tokens):
        self.tokens = list(tokens)
        self.index = 0

    def has_more(self):
        """Return True if at least one unread token remains."""
        return self.index < len(self.tokens)

    def current(self):
        """Return the next unread token without consuming it, or None."""
        if self.has_more():
            return self.tokens[self.index]
        return None

    def pop(self):
        """Consume and return the next token."""
        if not self.has_more():
            raise SyntaxError("Incomplete expression")
        token = self.tokens[self.index]
        self.index += 1
        return token

    def __len__(self):
        return len(self.tokens) - self.index
