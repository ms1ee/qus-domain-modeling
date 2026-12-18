"""Character buffer used by the lexer to walk through an input string."""


class Buffer:
    """A cursor over a source string.

    The buffer tracks the current character position so that the lexer can
    peek at and consume characters one at a time.
    """

    def __init__(self, source: str):
        self.source = source
        self.position = 0

    def has_more(self) -> bool:
        """Return True if there are unread characters left."""
        return self.position < len(self.source)

    def current(self):
        """Return the character at the current position, or None at the end."""
        if self.position < len(self.source):
            return self.source[self.position]
        return None

    def peek(self, offset: int = 1):
        """Return the character `offset` positions ahead, or None if past the end."""
        index = self.position + offset
        if 0 <= index < len(self.source):
            return self.source[index]
        return None

    def advance(self):
        """Consume and return the current character, or None at the end."""
        char = self.current()
        if char is not None:
            self.position += 1
        return char
