"""Character buffer used by the lexer to scan source text."""


class Buffer:
    """Holds an input string and a read position within it."""

    def __init__(self, source: str) -> None:
        self.source = source
        self.index = 0

    def has_more(self) -> bool:
        """Return True if there are unread characters left."""
        return self.index < len(self.source)

    def peek(self) -> str:
        """Return the current unread character. Caller must check has_more()."""
        return self.source[self.index]

    def peek_next(self):
        """Return the character after the current one, or None at end of input."""
        j = self.index + 1
        if j < len(self.source):
            return self.source[j]
        return None

    def advance(self) -> None:
        """Move the read position forward by one character."""
        self.index += 1
