"""Character-level input buffer used by the lexer."""


class Buffer:
    """A simple cursor over a source string.

    The lexer reads characters from a Buffer one at a time.
    """

    def __init__(self, source: str):
        self.source = source
        self.position = 0

    def current(self):
        """Return the current character, or None at end of input."""
        if self.position < len(self.source):
            return self.source[self.position]
        return None

    def pop(self):
        """Consume and return the current character, or None at end of input."""
        char = self.current()
        if char is not None:
            self.position += 1
        return char

    def has_more(self) -> bool:
        """Return True if unread characters remain."""
        return self.position < len(self.source)
