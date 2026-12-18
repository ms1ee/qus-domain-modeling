"""Character buffer used by the lexer."""


class Buffer:
    """A simple cursor over a source string."""

    def __init__(self, text: str):
        self.text = text
        self.index = 0

    def current(self):
        """Return the current character, or None at the end of the text."""
        if self.index < len(self.text):
            return self.text[self.index]
        return None

    def pop(self):
        """Consume and return the current character, or None at the end."""
        c = self.current()
        if c is not None:
            self.index += 1
        return c

    def has_more(self) -> bool:
        """Return True if unconsumed characters remain."""
        return self.index < len(self.text)
