"""A simple cursor over a list of tokens, used by the reader."""


class Buffer:
    """Sequential access to a list of tokens.

    current() returns the token at the cursor without consuming it, or None
    when the cursor is past the end. pop() consumes and returns the current
    token (or None when exhausted).
    """

    def __init__(self, tokens):
        self.tokens = list(tokens)
        self.index = 0

    def current(self):
        """Return the token at the cursor without advancing, or None."""
        if self.index < len(self.tokens):
            return self.tokens[self.index]
        return None

    def pop(self):
        """Consume and return the token at the cursor, or None if exhausted."""
        token = self.current()
        if token is not None:
            self.index += 1
        return token

    def has_more(self):
        """Return True if unconsumed tokens remain."""
        return self.index < len(self.tokens)
