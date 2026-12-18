"""Character buffer used by the lexer to scan an input string."""


class Buffer:
    """A cursor over an input string.

    The lexer reads characters from a Buffer one at a time. ``current``
    looks at the next character without consuming it, and ``pop`` consumes
    it. Both return ``None`` once the end of the input has been reached.
    """

    def __init__(self, text: str):
        self.text = text
        self.index = 0

    def current(self):
        """Return the next unread character, or None at end of input."""
        if self.index < len(self.text):
            return self.text[self.index]
        return None

    def pop(self):
        """Consume and return the next character, or None at end of input."""
        c = self.current()
        if c is not None:
            self.index += 1
        return c

    def __repr__(self):
        return f"Buffer({self.text!r}, index={self.index})"
