"""Character buffer used by the lexer to walk through an input string."""


class Buffer:
    """A cursor over an input string.

    The buffer exposes the current character, lookahead, and consuming
    operations so that the lexer can scan tokens one at a time.
    """

    def __init__(self, text):
        self.text = text
        self.index = 0

    def current(self):
        """Return the character at the cursor, or None at end of input."""
        if self.index < len(self.text):
            return self.text[self.index]
        return None

    def peek(self, offset=1):
        """Return the character `offset` positions ahead of the cursor, or None."""
        position = self.index + offset
        if position < len(self.text):
            return self.text[position]
        return None

    def pop(self):
        """Consume and return the character at the cursor (None at end of input)."""
        ch = self.current()
        if ch is not None:
            self.index += 1
        return ch

    def position(self):
        """Return the current cursor position."""
        return self.index

    def __repr__(self):
        return f"Buffer({self.text!r}, index={self.index})"
