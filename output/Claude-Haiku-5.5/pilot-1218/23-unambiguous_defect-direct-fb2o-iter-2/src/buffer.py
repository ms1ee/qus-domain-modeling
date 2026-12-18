"""Character buffer used by the lexer."""


class Buffer:
    """A cursor over an input string, consumed one character at a time."""

    def __init__(self, text):
        self.text = text
        self.index = 0

    def current(self):
        """Return the current character, or None at the end of input."""
        if self.index < len(self.text):
            return self.text[self.index]
        return None

    def pop(self):
        """Consume and return the current character (None at end of input)."""
        c = self.current()
        if c is not None:
            self.index += 1
        return c

    def position(self):
        """Return the current zero-based position in the input."""
        return self.index

    def __repr__(self):
        return f"Buffer({self.text!r}, index={self.index})"
