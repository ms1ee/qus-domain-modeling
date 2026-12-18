"""Character buffer used by the lexer."""

_WHITESPACE = " \t\r\n\f\v"


class Buffer:
    """A cursor over an input string.

    The lexer consumes characters from a Buffer one token at a time.
    """

    def __init__(self, text):
        self.text = text
        self.index = 0

    def peek(self, offset=0):
        """Return the character at ``index + offset`` or None past the end."""
        position = self.index + offset
        if 0 <= position < len(self.text):
            return self.text[position]
        return None

    def current(self):
        """Return the current character without consuming it, or None at the end."""
        return self.peek(0)

    def pop(self):
        """Consume and return the current character, or None at the end."""
        ch = self.current()
        if ch is not None:
            self.index += 1
        return ch

    def skip_whitespace(self):
        """Consume any whitespace characters at the cursor."""
        while self.current() is not None and self.current() in _WHITESPACE:
            self.pop()

    def at_end(self):
        """Return True when all characters have been consumed."""
        return self.index >= len(self.text)
