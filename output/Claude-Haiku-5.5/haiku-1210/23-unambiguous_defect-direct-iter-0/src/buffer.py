"""A cursor over a list of tokens used by the reader."""


class Buffer:
    """Sequential access to a list of tokens.

    current() peeks at the next token without consuming it, and returns None
    when the tokens are exhausted. pop() consumes and returns the next token.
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
        """Consume and return the next token, or None if exhausted."""
        token = self.current()
        if token is not None:
            self.index += 1
        return token

    def __repr__(self):
        return f"Buffer({self.tokens[self.index:]!r})"
