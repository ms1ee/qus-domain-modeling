"""Character cursor over the source text, used by the lexer."""


class Buffer:
    """A cursor over an input string.

    ``source`` is the text being read, ``index`` is the current position and
    ``last`` is the most recently produced token (None at the start).
    """

    def __init__(self, source):
        self.source = source
        self.index = 0
        self.last = None

    def has_more(self):
        """Return True if unread characters remain."""
        return self.index < len(self.source)

    def current_char(self):
        """Return the current character, or None at the end of the text."""
        if self.index < len(self.source):
            return self.source[self.index]
        return None
