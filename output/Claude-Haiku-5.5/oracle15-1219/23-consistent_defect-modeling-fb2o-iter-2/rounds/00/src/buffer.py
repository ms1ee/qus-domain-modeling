"""A simple cursor over a list of tokens used by the reader."""


class Buffer:
    """Sequential access to a list of tokens.

    The parser peeks at the current token with ``current()`` and consumes
    tokens with ``pop()`` or through ``src.reader.next_token``.
    """

    def __init__(self, tokens):
        self.tokens = list(tokens)
        self.index = 0

    def has_more(self):
        """Return True if there are unconsumed tokens left."""
        return self.index < len(self.tokens)

    def current(self):
        """Return the next token without consuming it, or None at the end."""
        if self.has_more():
            return self.tokens[self.index]
        return None

    def pop(self):
        """Consume and return the next token, or None at the end."""
        if not self.has_more():
            return None
        token = self.tokens[self.index]
        self.index += 1
        return token

    def __repr__(self):
        return f"Buffer({self.tokens!r}, index={self.index})"
