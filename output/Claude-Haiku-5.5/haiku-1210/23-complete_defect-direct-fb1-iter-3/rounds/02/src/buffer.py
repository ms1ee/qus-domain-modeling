"""A simple character buffer used by the lexer."""


class Buffer:
    """Holds a source string and a read position within it."""

    def __init__(self, source: str):
        self.source = source
        self.position = 0

    def current(self):
        """Return the character at the current position, or None at the end."""
        if self.position < len(self.source):
            return self.source[self.position]
        return None

    def pop(self):
        """Consume and return the current character, or None at the end."""
        ch = self.current()
        if ch is not None:
            self.position += 1
        return ch

    def __repr__(self):
        return f"Buffer({self.source!r}, position={self.position})"
