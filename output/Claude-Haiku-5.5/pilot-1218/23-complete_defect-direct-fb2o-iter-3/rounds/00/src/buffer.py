"""Character buffer used by the lexer."""


class Buffer:
    """A simple cursor over a string of source code."""

    def __init__(self, text):
        self.text = text
        self.index = 0

    def has_more(self):
        """Return True if there are unread characters left."""
        return self.index < len(self.text)

    def current(self):
        """Return the current character, or None at the end of the text."""
        if self.index < len(self.text):
            return self.text[self.index]
        return None

    def peek(self, offset=1):
        """Return the character at the given offset from the cursor, or None."""
        i = self.index + offset
        if 0 <= i < len(self.text):
            return self.text[i]
        return None

    def pop(self):
        """Consume and return the current character, or None at the end."""
        c = self.current()
        if c is not None:
            self.index += 1
        return c
