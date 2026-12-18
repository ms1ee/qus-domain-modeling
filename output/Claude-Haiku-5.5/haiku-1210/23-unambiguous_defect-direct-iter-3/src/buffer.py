"""A simple character buffer used by the lexer."""


class Buffer:
    """Sequential reader over a string with one-character lookahead."""

    def __init__(self, text):
        self.text = text
        self.index = 0

    def current(self):
        """Return the current character, or None at the end of the text."""
        if self.index < len(self.text):
            return self.text[self.index]
        return None

    def peek(self, offset=1):
        """Return the character `offset` positions ahead, or None."""
        position = self.index + offset
        if position < len(self.text):
            return self.text[position]
        return None

    def pop(self):
        """Consume and return the current character (None at the end)."""
        char = self.current()
        if char is not None:
            self.index += 1
        return char

    def position(self):
        """Return the current zero-based position in the text."""
        return self.index

    def __repr__(self):
        return f"Buffer({self.text!r}, index={self.index})"
