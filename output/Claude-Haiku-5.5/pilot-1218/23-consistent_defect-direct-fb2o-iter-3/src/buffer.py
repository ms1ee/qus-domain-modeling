"""Character buffer used by the lexer."""


class Buffer:
    """A simple cursor over an input string."""

    def __init__(self, source: str):
        self.source = source
        self.index = 0

    def current(self):
        """Return the current character, or None at the end of input."""
        if self.index < len(self.source):
            return self.source[self.index]
        return None

    def pop(self):
        """Return the current character and advance; None at the end of input."""
        ch = self.current()
        if ch is not None:
            self.index += 1
        return ch

    def has_more(self) -> bool:
        """Return True if unread characters remain."""
        return self.index < len(self.source)

    def __repr__(self):
        return f"Buffer({self.source!r}, index={self.index})"
