"""Character buffer used by the lexer to scan source text."""


class Buffer:
    """A read cursor over a source string."""

    def __init__(self, source: str):
        self.source = source
        self.position = 0

    def current(self):
        """Return the character at the cursor, or None at the end of input."""
        if self.position < len(self.source):
            return self.source[self.position]
        return None

    def pop(self):
        """Return the character at the cursor and advance; None at the end."""
        ch = self.current()
        if ch is not None:
            self.position += 1
        return ch

    def has_more(self) -> bool:
        """Return True if unread characters remain."""
        return self.position < len(self.source)
