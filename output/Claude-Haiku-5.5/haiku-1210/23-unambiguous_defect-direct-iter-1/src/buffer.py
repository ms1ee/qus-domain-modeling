"""A cursor over a list of tokens, used by the reader."""


class Buffer:
    """Sequential access to a list of tokens.

    current() returns the token at the cursor without consuming it, or None
    when the buffer is exhausted. pop() consumes and returns the token at the
    cursor.
    """

    def __init__(self, tokens):
        self.tokens = list(tokens)
        self.index = 0

    def has_more(self):
        """Return True if there are unread tokens left."""
        return self.index < len(self.tokens)

    def current(self):
        """Return the next unread token without consuming it, or None."""
        if self.has_more():
            return self.tokens[self.index]
        return None

    def pop(self):
        """Consume and return the next token.

        Raises SyntaxError("Incomplete expression") if no tokens remain.
        """
        if not self.has_more():
            raise SyntaxError("Incomplete expression")
        token = self.tokens[self.index]
        self.index += 1
        return token
