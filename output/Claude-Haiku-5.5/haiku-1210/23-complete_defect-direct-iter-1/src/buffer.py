"""Character buffer used by the lexer."""


class Buffer:
    """A simple cursor over a source string."""

    def __init__(self, source: str):
        self.source = source
        self.index = 0

    def current(self):
        """Return the current character without consuming it, or None at end."""
        if self.index < len(self.source):
            return self.source[self.index]
        return None

    def pop(self):
        """Consume and return the current character, or None at end."""
        char = self.current()
        if char is not None:
            self.index += 1
        return char

    def has_more(self) -> bool:
        """Return True if unconsumed characters remain."""
        return self.index < len(self.source)

    def __repr__(self):
        return f"Buffer({self.source!r}, index={self.index})"
