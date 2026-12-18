"""Character buffer used by the lexer to scan source text."""


class Buffer:
    """A simple cursor over a source string."""

    def __init__(self, source: str):
        self.source = source
        self.position = 0

    def has_more(self) -> bool:
        """Return True if there are unread characters left."""
        return self.position < len(self.source)

    def current(self):
        """Return the current character, or None at end of input."""
        if self.has_more():
            return self.source[self.position]
        return None

    def peek(self, offset: int = 1):
        """Return the character at position + offset, or None if out of range."""
        index = self.position + offset
        if 0 <= index < len(self.source):
            return self.source[index]
        return None

    def pop(self):
        """Consume and return the current character, or None at end of input."""
        char = self.current()
        if char is not None:
            self.position += 1
        return char

    def remove_front(self):
        """Alias of pop(): consume and return the current character."""
        return self.pop()
